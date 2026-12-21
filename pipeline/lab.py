"""Local D5 controlled studies. Every pair has the same narration, titles and timebase."""
import hashlib, json, subprocess, wave, tempfile, os
from pathlib import Path
import numpy as np
from PIL import Image
from . import picture as pic, shelf, voiceflow as wf, studio, studies as st
ROOT=shelf.ROOT/'lab'

def audio(mode,paths,tmp):
    if mode=='veil':
        data=wf.read(pic.ROOT/'lantern-latest.json')
        mix=Path(data['stems'])
        hashes=data['nodes']['sound']['outputs']
        event='sfx.glass@1'
    else:
        r=wf.read(studio.ROOT/'versions/72bb9ac81ec2124866e5.json')['result']
        mix=studio.ROOT/r['nodes']['mix']['path']
        hashes=r['nodes']['mix']['outputs']
        event='sfx.glow@1'
    n=st.COUNT[mode]*1600
    def read(p,start,count):
        with wave.open(str(p),'rb') as w:
            shelf.require((w.getframerate(),w.getsampwidth(),w.getnchannels())==(48000,2,2),'Bad stem')
            w.setpos(start)
            return np.frombuffer(w.readframes(count),'<i2').reshape(-1,2).astype(float)
    for k in ('voice.wav','music.wav'):shelf.require(wf.digest(mix/k)==hashes[k],'Source changed')
    samples=sum(read(mix/k,st.START[mode]*1600,n) for k in ('voice.wav','music.wav'))
    start=round((.38 if mode=='veil' else 4.12)*48000)
    fx=read(paths[event],0,n-start)
    samples[start:start+len(fx)]+=fx*.38
    ramp=np.linspace(0,1,2400)[:,None]
    samples[:2400]*=ramp
    samples[-2400:]*=ramp[::-1]
    samples*=min(1.,29000/max(1,np.max(abs(samples))))
    path=tmp/(mode+'.wav')
    with wave.open(str(path),'wb') as w:
        w.setparams((2,2,48000,n,'NONE','NONE'))
        w.writeframes(np.rint(samples).astype('<i2').tobytes())
    return path,dict(start=st.START[mode],sample_count=n,event=event,event_at=start,
            source={k:hashes[k] for k in ('voice.wav','music.wav')},sha256=wf.digest(path))

def encoded_audio(path):
    raw=subprocess.check_output([pic.FF,'-nostdin','-v','error','-i',path,'-map','0:a:0','-c:a','copy','-f','adts','-'])
    shelf.require(len(raw)>100,'Missing AAC')
    return hashlib.sha256(raw).hexdigest()

def render(tmp,scene,settings,source):
    movie=tmp/'clip.mp4'
    p=subprocess.Popen([pic.FF,'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','720x1280',
        '-r','30','-i','-','-i',source,'-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','veryfast',
        '-crf','14','-threads','5','-pix_fmt','yuv420p','-c:a','aac','-b:a','224k','-movflags','+faststart',
        movie],stdin=subprocess.PIPE)
    count=st.COUNT[scene.mode]
    frames=[]
    captions=hashlib.sha256()
    try:
        for i in range(count):
            frame=scene.draw(i,settings)
            if i==32:frame.resize((270,480),Image.Resampling.LANCZOS).save(tmp/'preview.jpg',quality=93)
            rgb=frame.tobytes()
            frames.append(hashlib.sha256(rgb).hexdigest())
            captions.update(frame.crop((0,966,720,1280)).tobytes())
            p.stdin.write(rgb)
    finally:
        p.stdin.close()
        p.wait()
    shelf.require(p.returncode==0,'Encode failed')
    pic.verify(movie,dict(fps=[30,1],samples=count*1600),count,(720,1280),True)
    wf.atomic(tmp/'metrics.json',dict(settings=settings,count=count,frames=frames,caption_sha256=captions.hexdigest(),
                audio_sha256=encoded_audio(movie),video_sha256=wf.digest(movie)))

def compare(left,right,field):
    changed=[k for k in left['settings'] if left['settings'][k]!=right['settings'][k]]
    shelf.require(changed==[field],'More than one variable changed')
    for name in ('count','caption_sha256','audio_sha256'):
        shelf.require(left[name]==right[name],'Mismatch '+name)
    different=[n for n,(x,y) in enumerate(zip(left['frames'],right['frames'],strict=True)) if x!=y]
    shelf.require(different,'Identical samples')
    if field=='curve':
        shelf.require(different[0]>0 and different[-1]<left['count']-1,'Endpoints drifted')
    return dict(variable=field,first_changed=different[0],last_changed=different[-1],
                changed_frames=len(different),frames=left['count'],audio=left['audio_sha256'],captions=left['caption_sha256'])

def main():
    catalog=wf.read(shelf.ROOT/'catalog.json')
    with wf.exclusive(ROOT),tempfile.TemporaryDirectory(dir=ROOT) as temp:
        b=studio.Build(ROOT)
        engine=[wf.digest(Path(f)) for f in (__file__,st.__file__,st.a.__file__,pic.FF)]
        engine+=[wf.digest(Path('C:/Windows/Fonts')/f) for f in st.a.FILES]+[Image.__version__]
        trials=[]
        for mode in st.KEYS:
            lock=shelf.select(st.KEYS[mode])
            paths=shelf.resolve(lock)
            scene=st.Scene(mode,paths,catalog)
            source,stem=audio(mode,paths,Path(temp))
            for ident,topic,field,one,two,title,question in st.STUDIES:
                if mode!=topic:continue
                sides=[]; metrics=[]
                for value in (one,two):
                    settings={**st.DEFAULT,field:value}
                    name=mode+'-'+wf.key(settings)[:10]
                    target=b.stage(name,[settings,engine,lock,stem],['clip.mp4','metrics.json','preview.jpg'],
                           lambda tmp:render(tmp,scene,settings,source))
                    m=wf.read(target/'metrics.json')
                    metrics.append(m)
                    sides.append(dict(file=(target/'clip.mp4').relative_to(ROOT).as_posix(),
                        image=(target/'preview.jpg').relative_to(ROOT).as_posix(),sha256=m['video_sha256'],value=value))
                quality=compare(*metrics,field)
                trials.append(dict(id=ident,mode=mode,title=title,question=question,variants=sides,qc=quality,lock=lock,stem=stem))
                print(ident,quality['changed_frames'],flush=True)
        suite=dict(format=1,version=wf.key(trials),tests=trials,status='pending-human-review')
        wf.atomic(ROOT/'tests.json',suite)
        b.event('verified',suite=suite['version'],unique=len(b.nodes))
if __name__=='__main__':main()

