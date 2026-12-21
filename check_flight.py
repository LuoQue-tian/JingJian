"""Isolated acceptance fixtures. Never invoke a model, the official queue or Resolve."""
from pathlib import Path
from copy import deepcopy
from time import monotonic
from pipeline import storyboard as sb, continuity as ct, voiceflow as wf, quick_edit as qe

ROOT = Path(__file__).parent/'bench/flight'
OUT = Path(__file__).parent/'docs/video-agent/r43'
FIXTURES = {
    'Welcome':[
        ('Our guide sees a new friend.', '向导看见了新朋友。','A new friend','rest',''),
        ('She waves to welcome him.', '她挥手欢迎他。','A friendly wave','wave',''),
        ('A nod can say welcome, too.', '点头也可以表示欢迎。','A gentle nod','nod','')],
    'Agree':[
        ('Do you like this meadow?', '你喜欢这片草地吗？','A question','rest',''),
        ('Our guide nods to say yes.', '向导点头表示赞同。','Yes','nod',''),
        ('To agree is to share a view.', 'Agree 是意见一致。','The same view','rest','')],
    'Vanish':[
        ('Can you see the moth?', '看到那只飞蛾了吗？','In plain sight','hover',''),
        ('It slips behind a leaf.', '它躲到叶片后面。','Behind a leaf','cover','叶片挡住部分翅膀'),
        ('To vanish is to disappear.', 'Vanish 是消失的意思。','Out of sight','off','最后只保留空镜')],
    'Return':[
        ('The flowers stand alone.', '花丛静静等待。','Waiting','off','开场空镜引出主角'),
        ('Will the moth return?', '飞蛾会回来吗？','Come back','glide',''),
        ('To return is to come back.', 'Return 是回来的意思。','Home again','hover','')]
}


def fixture(word):
    rows = FIXTURES[word]
    style = 'guide' if word in ('Welcome','Agree') else 'flight'
    cast = ct.defaults(len(rows),style)
    shots = []
    for ref,(en,zh,title,pose,note) in zip(cast,rows):
        ref.update(pose=pose,note=note)
        shots.append(dict(en=en,zh=zh,title=title,basis='自拟例句 · '+en,
                          intent=note or '连接单词与角色运动',need='无'))
    return dict(theme=('用向导讲 ' if style=='guide' else '用飞蛾讲 ')+word,word=word,audience=sb.AUDIENCES[0],style=style,
                music='暖调琶音',shots=shots,cast=cast)


def make(draft):
    before = monotonic()
    signature = sb.review(draft)[-1]
    state = sb.produce(ROOT,draft,signature)
    elapsed = round(monotonic()-before,3)
    assert state['status']=='ready' and state['human']=='pending' and not state['publishable']
    assert state['externalCalls']==state['costFen']==0
    folder = ROOT/state['package']
    report = wf.read(folder/'continuity.json')
    assert [r['reference'] for r in report['shots']]==draft['cast']
    assert report['video']==wf.digest(folder/(draft['word']+'.mp4'))
    q = qe.Draft(ROOT,state['run'])
    assert q.options['cast']==draft['cast'] and len(q.files)==19
    assert sb.delivery(ROOT,sb.restore(sb.archive(ROOT,draft)))['run']==state['run']
    return dict(seconds=elapsed,state=state,files=q.files,inspection=report)


def changed(state):
    return [n['id'] for n in state['nodes'] if n['status']!='hit']


if __name__=='__main__':
    import sys
    for word in sys.argv[1:] or FIXTURES:
        original = fixture(word)
        first = make(original)
        record = OUT/(word+'.json')
        if not record.exists() or wf.read(record)['state']['run']!=first['state']['run']:
            wf.atomic(record,first)
        else:
            assert wf.read(record)['files']==first['files']
        print(word,first['seconds'],changed(first['state']),flush=True)
        if word in ('Return','Welcome'):
            clone = deepcopy(original)
            clone['cast'][1].update(look='jade@1',note=('第二镜穿绿色外套示范动作，下一镜回到黄色' if word=='Welcome'
                                                      else '第二镜用青玉色表现想象，下一镜恢复琥珀色'))
            variant = make(clone)
            assert set(changed(variant['state'])) <= {'board/s02','motion/s02','assembly','review','handoff'}
            same = [k for k,v in first['files'].items() if variant['files'][k]==v]
            assert all(n in same for n in ['01-s01.mp4','03-s03.mp4','timeline.csv','timeline.fcpxml',
                       'voice.wav','music.wav','sfx.wav','mix.wav','English.srt','Chinese.srt','timings.json'])
            assert '02-s02.mp4' not in same
            restored = make(original)
            assert restored['files']==first['files'] and not changed(restored['state'])
            assert restored['state']['run']==first['state']['run']
            variant.update(identical=same,restored=restored['state']['run'],restoreSeconds=restored['seconds'],
                           restoreHits=len(restored['state']['nodes']))
            target = OUT/('coat.json' if word=='Welcome' else 'variant.json')
            if not target.exists() or wf.read(target)['state']['run']!=variant['state']['run']:
                wf.atomic(target,variant)
            print('variant',variant['seconds'],changed(variant['state']),'rollback',restored['seconds'])
