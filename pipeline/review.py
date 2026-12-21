"""Generate a self-contained UI next to the local media. No server, no CDN."""
from .studio import ROOT,wf
from pathlib import Path
import re, os, tempfile

def rows(file):
    for block in file.read_text('utf-8-sig').strip().split('\n\n'):
        n,span,text=block.split('\n',2)
        x=list(map(int,re.findall(r'\d+',span)))
        if len(x)!=8:raise ValueError(span)
        ms=lambda h,m,s,f: ((h*60+m)*60+s)*1000+f
        yield [int(n),ms(*x[:4]),ms(*x[4:]),text]

def publish(root=ROOT):
    r=wf.read(root/'latest-delivery.json')
    def path(name,file):
        item=r['nodes'][name]
        p=root/item['path']/file
        if wf.digest(p)!=item['outputs'][file]:raise ValueError(file)
        return p.relative_to(root).as_posix()
    video=path('delivery','Spect.mp4')
    en=path('captions','English.srt')
    zh=path('captions','Chinese.srt')
    lines=[]
    for a,b in zip(rows(root/en),rows(root/zh),strict=True):
        if a[:3]!=b[:3]:raise ValueError('Subtitle timing mismatch')
        lines.append(a+[b[-1]])
    shots=sorted(int(k[5:]) for k in r['nodes'] if k.startswith('shot-'))
    data=dict(video=video,en=en,zh=zh,lines=lines,shots=shots,
              sha=r['nodes']['delivery']['outputs']['Spect.mp4'],provider=r['provider'],
              stems=[path('mix',k+'.wav') for k in ('voice','music','sfx','master')])
    html=(wf.HOME/'review.template.html').read_text('utf-8-sig').replace('__MEDIA__',wf.encode(data).replace('<',r'\u003c'))
    with tempfile.NamedTemporaryFile(dir=root,mode='w',encoding='utf8',delete=False) as f:
        f.write(html)
    os.replace(f.name,root/'Review.html')

if __name__=='__main__':publish()
