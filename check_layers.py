"""Measure the actual two Resolve guide deliveries (offline; no GUI automation)."""
from pathlib import Path
import sys
import numpy as np
from pipeline import cut_media as m, native_review
from pipeline.cut_project import Project


def frames(path,ns):
    expr='select='+'+'.join('eq(n\\,%d)'%n for n in ns)+',format=gray'
    data=m.run('ffmpeg','-v','error','-i',path,'-vf',expr,'-fps_mode','passthrough','-f','rawvideo','pipe:1').stdout
    return np.frombuffer(data,np.uint8).reshape(len(ns),1920,1080)


def sound(path):
    raw=m.run('ffmpeg','-v','error','-i',path,'-vn','-ar','48000','-ac','1','-f','f32le','pipe:1').stdout
    return np.frombuffer(raw,np.float32)[:576000].reshape(3,-1)


def scale(a,b,rect):
    y0,y1,x0,x1=rect
    y,x=np.mgrid[y0:y1:3,x0:x1:3]
    def distance(k):
        z=a[np.rint(959.5+(y-959.5)/k).astype(int),np.rint(539.5+(x-539.5)/k).astype(int)]
        return np.mean(np.abs(b[y,x].astype(float)-z))
    return min(range(996,1110),key=lambda k:distance(k/1000))/10


def check(first,second):
    ns=[0,60,119,120,135,150,165,180,195,210,222,230,239,240,300,359]
    ref=frames(first/'media-00.mp4',ns)
    reference=sound(first/'media-00.mp4')
    rendered=[]
    for job in (first,second):
        p=Project.open(job/'guide.jjcut')
        result=native_review.returned(job,p.sources,p.rows)
        print(job.name,result['sha'])
        for i,(u,v) in enumerate(zip(reference,sound(result['path']))):
            corr=np.corrcoef(u,v)[0,1]
            x=np.fft.irfft(np.fft.rfft(u)*np.conj(np.fft.rfft(v)))
            lag=np.argmax(x)
            if lag>len(x)//2:lag-=len(x)
            print('audio',i+1,round(corr,6),int(lag))
            assert corr>.98 and abs(lag)<=1
        video=frames(result['path'],ns)
        rendered.append(video)
        for n in (60,120,180,239,300):
            i=ns.index(n)
            a,b=ref[i],video[i]
            person=scale(a,b,(255,685,370,680))
            sky=scale(a,b,(145,312,2,290))
            caption=scale(a,b,(1480,1750,80,1000)) if n not in (120,239) else None
            print('frame',n,'actor',person,'cloud',sky,'subtitle',caption)
            target=1 if n==239 else .5 if n==180 else 0
            amp=p.rows[1]['review']['zoom']-100
            assert abs(person-(100+amp*target))<.6
            assert abs(sky-(100+.4*amp*target))<.6
            assert caption is None or abs(caption-100)<.3
        head=video[ns.index(239),:240,300:780]
        hits=np.where((head<95).sum(axis=1)>=6)[0]
        print('first dark row below header',int(min(hits[hits>99])))
        if job==second:assert min(hits[hits>99])>=120
    for n,a,b in zip(ns,*rendered):
        delta=np.abs(a.astype('int16')-b)
        if n<120 or n>=240:
            assert delta.mean()<2
        else:
            assert delta[970:1750].mean()<2
    print('A/B sample checks passed')


if __name__=='__main__':
    check(*map(Path,sys.argv[1:]))
