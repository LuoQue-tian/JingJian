"""Convert a trusted local Guide delivery into the review desk's versioned tracks."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import math
from PIL import Image, ImageDraw
from . import cut_media as media, flight, guide, continuity, film_art as art, field_scene as field
from .desk_core import check

ALPHA=['-c:v','prores_ks','-profile:v','4','-pix_fmt','yuva444p10le','-alpha_bits','16','-threads','6']
H264=['-c:v','libx264','-crf','15','-preset','fast','-pix_fmt','yuv420p','-threads','6']


def draw(s,topic,actor,count,k):
    n=s['seconds']*30
    ref=s['cast']
    if k=='title':
        base=Image.new('RGBA',(720,1280))
        art.spaced(base,58,'MEADOW    /    '+s['id'][1:]+'   OF   '+str(count).zfill(2),16,'#164754',4)
        art.label(base,360,726,topic,field.fit(topic,104,606))
        title=s['direction'].split('|',1)[1]
        art.label(base,360,829,title,field.fit(title,44,576),'#ffd785')
        ImageDraw.Draw(base).line((82,904,638,904),'#54817e',2)
    for j in range(n):
        u=j/(n-1)
        a=2*math.pi*u
        if k=='scene':
            im=flight.landscape().copy()
            d=ImageDraw.Draw(im,'RGBA')
            for i in range(26):
                x=(i*79+16*math.sin(i+a))%720
                y=443+76*math.sin(i*4.5+a)+27*math.cos(i*.32+2*a)
                d.ellipse((x,y,x+4,y+4),(255,249,199,175))
        elif k=='actor':
            im=Image.new('RGBA',(720,1280))
            if ref['pose']=='wave':
                ImageDraw.Draw(im).ellipse((183,486,292,556),'#af3d3b')
            if ref['pose']!='off':
                actor.render(im,u,ref)
        else:
            im=base.copy()
            ImageDraw.Draw(im).line((82,904,82+556*u,904),'#f6cb7e',3)
        yield im.tobytes()


def export(folder,dest):
    folder,dest=map(Path,(folder,dest))
    receipt=json.loads((folder/'receipt.json').read_text('utf8'))
    def verified(name):
        file=folder/name
        check(media.digest(file)==receipt['files'][name],name+' 与交付记录不匹配')
        return file
    plan=json.loads((folder.parent.parent/'runs'/folder.name/'plan.json').read_text('utf8'))['brief']
    rows=plan['shots']
    topic=plan['topic']
    check(topic.isascii() and topic.isalpha() and 1<=len(rows)<=8,'目前支持向导短课')
    evidence=json.loads(verified('continuity.json').read_text('utf8'))
    check(evidence['versions']==continuity.GUIDE and [x['reference'] for x in evidence['shots']]==[s['cast'] for s in rows],
          '角色版本或姿态不匹配')
    for s in rows:
        continuity.validate(s['cast'],s['id'])
        check(s['cast']['actor']==guide.ACTOR and s['cast']['pose']!='cover','不支持此角色或遮挡姿态')
    from .paths import ASSETS as root
    record=root/'records/character.guide@1.json'
    item=json.loads(record.read_text('utf8'))
    from .voiceflow import key
    check(key(item)==continuity.GUIDE[guide.ACTOR],'角色记录与版本锁不一致')
    atlas=root/item['file']
    check(media.digest(atlas)==item['sha256'],'角色图集发生变化')
    actor=guide.Guide(atlas)
    frames=sum(s['seconds'] for s in rows)*30
    dest.mkdir(parents=True)
    shutil.copyfile(verified(topic+'.mp4'),dest/'monitor.mp4')
    for name in ('voice.wav','music.wav','sfx.wav','English.srt','Chinese.srt','Bilingual.ass'):
        shutil.copyfile(verified(name),dest/name)
    for k in ('scene','actor','title'):
        print(k,flush=True)
        opaque=k=='scene'
        out=dest/(k+('.mp4' if opaque else '.mov'))
        with subprocess.Popen([media.tool('ffmpeg'),'-v','error','-nostdin','-f','rawvideo','-s','720x1280',
                               '-pix_fmt','rgb24' if opaque else 'rgba','-framerate','30','-i','pipe:0',
                               *(H264 if opaque else ALPHA),out],stdin=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as ff:
            for s in rows:
                for frame in draw(s,topic,actor,len(rows),k):ff.stdin.write(frame)
            ff.stdin.close()
            check(ff.wait()==0,k+' 编码失败')
    original=(dest/'Bilingual.ass').read_text('utf-8-sig')
    for style in ('En','Zh'):
        print(style,flush=True)
        lines=[x for x in original.splitlines() if not x.startswith('Dialogue:') or x.split(',')[3]==style]
        file=style+'.ass'
        (dest/file).write_text('\n'.join(lines)+'\n',encoding='utf8')
        subprocess.run([media.tool('ffmpeg'),'-v','error','-nostdin','-f','lavfi','-i',
                        'color=black@0:s=1080x1920:r=30,format=rgba','-vf','ass='+file+':alpha=1',
                        '-frames:v',str(frames),*ALPHA,style+'.mov'],cwd=dest,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    total=0
    cast=[]
    for s in rows:
        total+=s['seconds']*30
        cast.append(dict(id=s['id'],end=total,**s['cast']))
    files={f.name:media.digest(f) for f in dest.iterdir() if f.name not in ('En.ass','Zh.ass')}
    meta=dict(format='jjlayers-1',frames=frames,files=files,cast=cast,atlas=item['sha256'],version=continuity.GUIDE[guide.ACTOR])
    (dest/'layers.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
    print(dest,flush=True)


if __name__=='__main__':
    export(*sys.argv[1:])
