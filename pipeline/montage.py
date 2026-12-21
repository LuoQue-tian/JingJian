"""Local character edit. Rank whole subtitle cues, never infer their pictured action."""
from array import array
from bisect import bisect_right
from math import log10
import json
from pathlib import Path
import re

from . import cut_media as media
from .desk_core import check, FPS

SKILL = Path(__file__).resolve().parents[1]/'skills/character-montage/references/outline.json'


def propose(topic):
    check(0 < len(topic) <= 6000, '请填写 1–6000 字的人物混剪需求')
    spec = json.loads(SKILL.read_text(encoding='utf8'))
    preset = next(p for p in spec['presets']
                  if not p['keywords'] or any(k in topic for k in p['keywords']))
    return dict(skill=spec['version'], status=spec['status'], topic=topic, preset=preset['label'],
                beats=[dict(rule, intent=line, query=q)
                       for rule,(line,q) in zip(spec['beats'],preset['rows'],strict=True)])


def direct(topic):
    from . import deepseek_text as model
    plan=propose(topic)
    result=model.request_json(model.saved_key(),
        '根据主题编排人物混剪。只输出 JSON，对象 beats 数组与输入等长同序。每项仅有 intent（简短具体的找镜意图）和 query（2至4个用空格分隔的常见字幕词）。未经看片，不得声称素材中有特定内容。',
        dict(topic=topic,beats=[b['role'] for b in plan['beats']]),800)
    rows=result.get('beats') if isinstance(result,dict) else None
    check(type(rows) is list and len(rows)==len(plan['beats']),'模型段数异常')
    for beat,row in zip(plan['beats'],rows):
        check(type(row) is dict and set(row)=={'intent','query'} and
              all(isinstance(v,str) and v.isprintable() for v in row.values()),'混剪方案格式异常')
        model.no_secret(' '.join(row.values()))
        beat.update(row)
    terms(plan)
    plan['model']=model.MODEL
    return plan


def terms(plan):
    result = []
    for beat in plan['beats']:
        check(0 < len(beat['intent']) <= 160 and len(beat['query']) <= 100,
              '每行请写 1–160 字意图，检索词最多 100 字')
        result.append(list(dict.fromkeys(re.findall(r'\w+',beat['query'].lower()))))
    check(any(result),'至少为一段填写字幕词，空白行将跳过')
    return result


def select(src,idx,plan):
    check(idx['sourceSha']==src['sha'],'索引与原片不符')
    queries = terms(plan)
    cues = sorted(idx['cues'])
    # At most 32 states. Reserve a cue for just one role. Maximize coverage
    # before lexical support, then prefer unbroken action and room to breathe.
    states = {0: (0, {})}
    prev_end = 0
    for n,(a,b,line) in enumerate(cues):
        prev, prev_end = prev_end, max(prev_end,b)
        following = cues[n+1][0] if n+1<len(cues) else src['frames']
        if a<prev or b>min(following,src['frames']):
            continue
        pos = bisect_right(idx['cuts'],a)
        left,right = idx['cuts'][pos-1:pos+1]
        # Share inter-cue space without ever borrowing adjacent dialogue.
        lo = max(left,(prev+a)//2 if n else 0)
        hi = b if b>right else min(right,(following+b)//2 if n+1<len(cues) else right)
        before = list(states.items())
        for i,beat in enumerate(plan['beats']):
            words = [w for w in queries[i] if w in line.lower()]
            if not words:
                continue
            start,end = max(lo,a-beat['before']),min(hi,b+beat['after'])
            score = len(words)*1000 + end-b + a-start
            if beat['role']=='行动':
                score += min(6*FPS,b-a) - (300 if b>right else 0)
            pick = dict(a=start,b=end,hit=a,cueEnd=b,quote=line,words=words,
                        role=beat['role'],scene=[left,right],slot=i)
            for mask,(total,chosen) in before:
                dest = mask | (1<<i)
                if mask!=dest and total+score>states.get(dest,(-1,))[0]:
                    states[dest] = total+score, {**chosen,i:pick}
    mask = max(states,key=lambda m:(m.bit_count(),states[m][0]))
    check(mask,'没有独立完整的匹配字幕。请改用原字幕词，检查叠句或时间越界。')
    return [p for _,p in sorted(states[mask][1].items())]


def missing(plan,picks):
    used = {p['slot'] for p in picks if p.get('keep',True)}
    return [b['role'] for i,b in enumerate(plan['beats']) if i not in used]


def advice(plan,pick):
    beat = plan['beats'][pick['slot']]
    alerts = []
    if pick['cueEnd']>pick['scene'][1]:
        alerts.append('句中疑似切镜')
    if pick['role']=='行动' and pick['end']-pick['start']<3*FPS:
        alerts.append('动作不足 3 秒')
    if pick['end']-pick['cueEnd']<9:
        alerts.append('句尾不足 0.3 秒')
    return ' · '.join(alerts+[beat['watch']])


def check_joins(path,rows):
    """RMS at actual rough-cut boundaries, up to 100 ms per side. No gain changes."""
    def db(samples):
        check(samples,'切口缺少音频采样')
        return round(10*log10(max(1e-10,sum(x*x for x in samples)/len(samples))),1)

    joins = []
    at = 0
    for left,right in zip(rows,rows[1:]):
        at += left['b']-left['a']
        n = min(3,left['b']-left['a'],right['b']-right['a'])
        raw = media.run('ffmpeg','-v','error','-nostdin',*media.seek({'path':path},at-n),
                        '-t',str(2*n/FPS),'-vn','-ac','1','-ar','48000','-f','f32le','-').stdout
        x = array('f',raw)
        mid = n*48000//FPS
        joins.append(dict(frame=at,framesPerSide=n,left=db(x[:mid]),right=db(x[mid:2*mid])))
    return joins


def review_rows(origin):
    at = 0
    joins = {j['frame']:j for j in origin.get('joins',[])}
    for p in origin['picks']:
        if not p['keep']:
            continue
        j = joins.get(at)
        yield dict(frame=at,source=p['start'],role=p['role'],quote=p['quote'],
                   intent=origin['outline']['beats'][p['slot']]['intent'],
                   watch=advice(origin['outline'],p),
                   sound=f'{j["left"]} → {j["right"]} dBFS' if j else '')
        at += p['end']-p['start']
