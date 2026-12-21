"""Offline two-cut screening room for D4 episodes, no playback on startup."""
from pathlib import Path
from . import voiceflow as wf, picture, review
def info(name):
    root=picture.ROOT
    r=wf.read(root/(name+'-latest.json'))
    t=wf.read(Path(r['receipt']).with_name('timeline.json'))
    assert r['version']==t['version'] and r['sha256']==wf.digest(Path(r['video']))
    def rel(p):return Path(p).relative_to(root).as_posix()
    titles=Path(r['titles'])
    shots=[dict(id=s['id'],start=s['start'],end=s['end'],title=s['scene']['title'],key=s['key']) for s in t['shots']]
    lines=[]
    for c,(i,a,b,en),zh in zip(t['cues'],review.rows(titles/'English.srt'),review.rows(titles/'Chinese.srt'),strict=True):
        assert (i,a,b)==tuple(zh[:3]) and c['en']==en and c['zh']==zh[-1]
        lines.append(dict(id=c['id'],start=a/1000,end=b/1000,en=en,zh=zh[-1]))
    return dict(name=name,video=rel(r['video']),version=t['version'],sha256=r['sha256'],fps=t['fps'][0]/t['fps'][1],
                frames=t['frames'],shots=shots,cues=lines,
                assets=[rel(titles/s) for s in ['English.srt','Chinese.srt']]+[rel(Path(r['stems'])/s) for s in ['voice.wav','music.wav','sfx.wav','master.wav']])
if __name__=='__main__':
    template=(wf.HOME/'screening.html').read_text('utf-8-sig')
    data=[info(k) for k in ['lantern','quiz']]
    (picture.ROOT/'Watch.html').write_text(template.replace('__PROJECTS__',wf.encode(data).replace('<',r'\u003c')),'utf8')

