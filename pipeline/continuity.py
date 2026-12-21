"""Bound the cast to specific shots. Inspect decoded output, not just the render plan."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from . import flight, guide, master_av as av, voiceflow as wf, deepseek_text as cloud
from .executor import check


CAST = {'flight':flight,'guide':guide}
GUIDE = {guide.ACTOR:'7147cbebce7261eb06bae1f4ffbc2006a48ec320509eb60dfc902b076051095f'}
PINNED = {
    'part.wing@1':'5ea230a44b15ccfd52de7d944d98dd073ae51d9b6b60f7950b99141e24fa24eb',
    'character.moth@1':'74655b89747c485a3cce969143fe80b9ea539519806ad4b5ed1598aefdd34492',
}


def defaults(count, style='flight'):
    actor = CAST[style]
    return [dict(actor=actor.ACTOR,style=flight.STYLE,pose=list(actor.POSES)[i%3],
                 look='amber@1',note='') for i in range(count)]


def validate(ref, shot):
    check(isinstance(ref,dict) and set(ref)=={'actor','style','pose','look','note'},shot+' 缺少角色或参考字段')
    actor = guide if ref['actor']==guide.ACTOR else flight
    check(ref['actor']==actor.ACTOR,shot+' 角色缺失或版本不同')
    check(ref['style']==flight.STYLE,shot+' 风格版本不一致')
    for k,allowed in [('pose',actor.POSES),('look',actor.LOOKS)]:
        check(type(ref[k]) is str and ref[k] in allowed,shot+' 未登记的姿态或造型')
    note = ref['note']
    check(type(note) is str and len(note)<=60 and (not note or note.isprintable()),shot+' 例外说明限单行 60 字')
    cloud.no_secret(note)
    if ref['pose']=='off':
        check(ref['look']=='amber@1',shot+' 离场镜不能指定换色')
    if ref['pose'] in ('off','cover') or ref['look']!='amber@1':
        check(note.strip(),shot+' 遮挡、离场或换色需要填写原因')


def bind(plan, cast):
    """Enrich only the production plan. Keep the generic planner input contract intact."""
    shots = plan['brief']['shots']
    check(type(cast) is list and len(cast)==len(shots),'逐镜角色表不完整')
    boards = {n['id']:n for n in plan['nodes']}
    reference = dict(renderer=wf.digest(Path(flight.__file__)),palette=flight.PALETTE,
                     verifier=wf.digest(Path(__file__)))
    for shot, ref in zip(shots,cast):
        key = shot['id']
        validate(ref,key)
        check(shot['asset']==ref['actor'] and ref['actor'] in plan['lock'],key+' 缺少锁定角色')
        pin = GUIDE if ref['actor']==guide.ACTOR else PINNED
        check(boards['board/'+key]['input']['versions']==pin,key+' 角色或翅膀参考版本漂移')
        shot['cast'] = dict(ref)
        boards['board/'+key]['input'].update(cast=dict(ref),reference=reference)
    check(any(r['pose']!='off' for r in cast),'至少一镜需要主角出镜')
    from . import planner
    plan['nodes'] = planner.order(plan['nodes'])
    del plan['id']
    plan['id'] = wf.key(plan)


def measure(actual, expected, clean, shot):
    """Use local tiles as well as a mask: catch both missing and extra subjects."""
    delta = np.abs(actual.astype('int16')-expected.astype('int16')).mean(axis=2)
    mask = np.abs(clean.astype('int16')-expected.astype('int16')).max(axis=2)>32
    peak = float(delta.reshape(15,40,18,40).mean(axis=(1,3)).max())
    count = int(mask.sum())
    check((shot['cast']['pose']=='off' and count==0) or
          (shot['cast']['pose']!='off' and count>2200),shot['id']+' 角色参考不可见')
    loss = float(delta[mask].mean()) if count else 0
    check(peak<18 and loss<14,shot['id']+' 实际画面与角色或风格参考不一致')
    box = None
    if count:
        y,x = np.where(mask)
        box = [int(x.min()),int(y.min()),int(x.max())+1,int(y.max())+1]
    return dict(referenceBox=box,referenceCoverage=round(count/mask.size,5),
                subjectMAE=round(loss,3),worstTileMAE=round(peak,3))


def inspect(folder,plan,assets):
    brief = plan['brief']
    shots = brief['shots']
    numbers = []
    start = 0
    for s in shots:
        n = s['seconds']*30
        numbers.extend((start,start+n//2,start+n-1))
        start += n
    video = folder/(brief['topic']+'.mp4')
    raw = av.ff(folder,'-i',video,'-vf',av.select(numbers)+
                ',scale=720:1280:flags=lanczos:in_color_matrix=bt709,crop=720:600:0:0,format=rgb24',
                '-fps_mode','passthrough','-f','rawvideo','pipe:1').stdout
    check(len(raw)==len(numbers)*720*600*3,'角色抽帧数量异常')
    decoded = np.frombuffer(raw,'uint8').reshape(-1,600,720,3)
    sheet = Image.new('RGB',(1104,len(shots)*260+64),'#102732')
    draw = ImageDraw.Draw(sheet)
    for i,name in enumerate(('LOCKED MID','FIRST','MIDDLE','LAST')):
        draw.text((18+272*i,20),name,font=flight.art.font(20,4),fill='#ffdda3')
    rows = []
    for i,s in enumerate(shots):
        ref = s['cast']
        validate(ref,s['id'])
        scene = flight.Flight(brief['topic'],s,assets[s['asset']],len(shots))
        evidence = []
        y = 57+i*260
        for j,n in enumerate((0,scene.n//2,scene.n-1)):
            k = i*3+j
            actual = decoded[k]
            expected = np.asarray(scene.frame(n))[:600]
            clean = np.asarray(scene.frame(n,omit=True))[:600]
            evidence.append(dict(frame=numbers[k],**measure(actual,expected,clean,s)))
            if j==1:
                sheet.paste(Image.fromarray(expected).resize((264,220)),(12,y))
            sheet.paste(Image.fromarray(actual).resize((264,220)),(284+272*j,y))
        caption = f"{s['id']}    {ref['actor']}    /    {ref['pose']}    /    {ref['look']}    /    {ref['style']}"
        draw.text((14,y+223),caption,font=flight.art.font(17,4),fill='#c3e1d9')
        rows.append(dict(shot=s['id'],reference=ref,samples=evidence))
    sheet.save(folder/'continuity.jpg',quality=94)
    board = next(n for n in plan['nodes'] if n['kind']=='board')
    wf.atomic(folder/'continuity.json',dict(shots=rows,versions=board['input']['versions'],
              style=board['input']['reference'],video=wf.digest(video),human='pending',
              frames='zero-based, first/mid/last, upper 720x600',scope='internal-preview'))
