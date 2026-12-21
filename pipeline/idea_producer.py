"""Render an approved local idea draft into the existing review project."""
from pathlib import Path
import subprocess
from uuid import uuid4

import numpy as np
from . import idea, studio_session as studio, voiceflow as wf, film_audio, cut_media as media
from .tools import speech
from .desk_core import check
from . import rail, idea_sound
from .rail import plate as Plate
from .motion_direction import timing

R=48000


def validate(d):
    check(d['ratio'] in idea.RATIO and d['voice'] in idea.VOICES and d['music'] in idea.MUSIC,
          '请选画幅、配音和配乐')
    check(0<len(d['title'])<=16 and 3<=len(d['shots'])<=6,'请填 1–16 字片名和 3–6 镜')
    total=0
    for i,s in enumerate(d['shots'],1):
        check(0<len(s['line'])<=52 and 0<len(s['word'])<=10 and s['scene'] in idea.SCENES,
              f'第 {i} 镜请填写完整，题签最多 10 字，台词最多 52 字')
        check(type(s['seconds']) is int and 2<=s['seconds']<=30,'每镜请写 2–30 整秒')
        total+=s['seconds']
        check(not timing(0,s['seconds']*30,s['line'])['shortBy'],f'第 {i} 镜阅读时间偏短，请加时或精简')
    check(total<=60,'当前样片总长最多 60 秒')
    return total


def stills(d):
    validate(d)
    result=[]
    for i in range(len(d['shots'])):
        plate=Plate(d,i)
        try:
            result.append(plate.frame(.5))
        finally:
            if hasattr(plate,'close'):
                plate.close()
    return result


def mix(tmp,d,seconds,progress):
    voice=np.zeros((seconds*R,2),np.float32)
    music=np.zeros_like(voice)
    info=[]
    if d['music']=='夜曲':
        music=idea_sound.nocturne(tmp,d,seconds)
        film_audio.write(tmp/'score.wav',music)
    elif d['music']!='无配乐':
        film_audio.score(tmp,'Resilient' if d['music']=='弦音' else 'Intermittent',seconds)
        music=film_audio.read(tmp/'score.wav')*.88
    at=0
    for i,s in enumerate(d['shots'],1):
        n=s['seconds']*R
        receipt=dict(start=at//1600,end=(at+n)//1600)
        if d['voice']!='无旁白':
            progress(f'测量第 {i} 镜中文旁白')
            mono,receipt['voiceReused']=idea_sound.cached_take(tmp,i,s['line'],d['voice'])
            if len(mono)>n-.36*R:
                speed=len(mono)/(n-.36*R)
                check(speed<=1.22,f'第 {i} 镜旁白长 {len(mono)/R:.1f} 秒，请加到 {int(np.ceil(len(mono)/R+.36))} 秒或精简台词。')
                raw=media.run('ffmpeg','-v','error','-i',tmp/f'line-{i}.wav','-af',
                       f'atrim=start_sample=0,atempo={speed:.5f}','-ar','48000','-ac','1','-f','f32le','-').stdout
                mono=np.frombuffer(raw,'<f4')
                active=np.flatnonzero(abs(mono)>.001)
                check(len(active)>0,'加速后语音异常')
                mono=mono[max(0,active[0]-960):active[-1]+2160]
                mono=mono*(.67/np.max(abs(mono)))
            check(len(mono)<=n-.20*R,f'第 {i} 镜旁白过长，请加一秒')
            a=at+min(int(.30*R),(n-len(mono))//2)
            b=a+len(mono)
            receipt.update(voiceIn=a,voiceOut=b)
            voice[a:b]=mono[:,None]
            music[a:b]*=.52
            lo,hi=max(at,a-9600),min(b+16800,at+n)
            music[lo:a]*=np.linspace(1,.52,a-lo)[:,None]
            music[b:hi]*=np.linspace(.52,1,hi-b)[:,None]
        at+=n
        info.append(receipt)
    for p,x in [('narration',voice),('mix',voice+music)]:
        if np.max(abs(x))>0:
            film_audio.write(tmp/(p+'.wav'),x*min(1,.89/np.max(abs(x))))
        elif p=='mix':
            speech._write_wav(tmp/'mix.wav',speech._to_pcm16(x[:,0]))
    return info


def encode(plate,path,frames):
    args=[media.tool('ffmpeg'),'-v','error','-f','rawvideo','-pixel_format','rgb24',
          '-video_size',f'{plate.w}x{plate.h}','-framerate','30','-i','pipe:0','-c:v','libx264',
          '-threads','4','-g','30','-bf','0','-preset','veryfast','-crf','15','-pix_fmt','yuv420p',path]
    with subprocess.Popen(args,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as enc:
        for k in range(frames):
            u=k/(frames-1)
            enc.stdin.write(plate.pixels(u) if hasattr(plate,'pixels') else plate.frame(u).tobytes())
    check(enc.returncode==0 and int(media.probe(path)[0]['nb_frames'])==frames,'画面编码失败')


def make(d,approval,progress=print,root=studio.ROOT):
    seconds=validate(d)
    check(approval==wf.key(d),'方案已变更，请重新检查')
    folder=root/uuid4().hex
    folder.mkdir(parents=True)
    wf.atomic(folder/'approved.json',d)
    info=mix(folder,d,seconds,progress)
    cache=root/'idea-plates'
    cache.mkdir(exist_ok=True)
    files=[]
    from . import idea_art
    engine=[wf.digest(Path(p)) for p in (idea_art.__file__,rail.__file__,rail.SHADER)]
    for i,(s,r) in enumerate(zip(d['shots'],info)):
        name=wf.key([engine,wf.digest(Path(__file__)),i,d['ratio'],d['reference']['style']['id'],
                      d['title'] if i==0 else '',s])
        file=cache/(name+'.mp4')
        stamp=cache/(name+'.json')
        reuse=stamp.exists() and file.exists() and wf.read(stamp)['sha']==media.digest(file)
        progress(f'第 {i+1} 镜  {s["scene"]}  ·  '+('复用' if reuse else '本机逐帧绘制'))
        plate=Plate(d,i)
        try:
            plate.frame(.5).save(folder/f'shot-{i+1}.png')
            if not reuse:
                temp=folder/f'part-{i}.mp4'
                encode(plate,temp,s['seconds']*30)
                temp.replace(file)
                wf.atomic(stamp,dict(sha=media.digest(file)))
        finally:
            if hasattr(plate,'close'):
                plate.close()
        r.update(cache=name,reused=reuse)
        files.append('file '+file.name+'\n')
    listing=cache/(folder.name+'.txt')
    listing.write_text(''.join(files),encoding='ascii')
    src=folder/'original.mp4'
    media.run('ffmpeg','-v','error','-nostdin','-f','concat','-safe','1','-i',listing,
              '-i',folder/'mix.wav','-map','0:v','-map','1:a','-c:v','copy','-c:a','aac',
              '-b:a','320k','-movflags','+faststart',src)
    project=studio.Project(edit=True,export=True)
    project.add([src])
    project.replace([dict(source=0,a=r['start'],b=r['end']) for r in info])
    project.history.clear()
    return studio.Session.start(folder,project,dict(theme=d['title'],idea=d,execution=info,
                                approval=approval),src,progress)
