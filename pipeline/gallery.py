"""Generate synchronized two-up comparison reels and verified gallery metadata."""
from pathlib import Path
import wave, json, os, tempfile
import numpy as np
from PIL import Image
from . import lab, shelf, voiceflow as wf, studio, picture as pic

ROOT=shelf.ROOT
def preview(r,path,out):
    if path.suffix=='.wav':
        with wave.open(str(path)) as w:
            pcm=np.frombuffer(w.readframes(w.getnframes()),'<i2').astype(float)
        vals=[float(np.max(abs(z))) for z in np.array_split(pcm,86)]
        return dict(peaks=[round(v/max(vals),3) for v in vals])
    with Image.open(path) as im:
        c=r['recipe'].get('cell')
        if c:im=im.crop((0,0,*c))
        im.thumbnail((600,390),Image.Resampling.LANCZOS)
        im.save(out)
    return dict(preview=out.relative_to(ROOT).as_posix())

def data():
    suite=wf.read(lab.ROOT/'tests.json')
    shelf.require(suite['version']==wf.key(suite['tests']),'Changed test manifest')
    table=wf.read(ROOT/'catalog.json')
    shelf.select(table)
    out=ROOT/'previews'
    out.mkdir(exist_ok=True)
    items=[{**r,**preview(r,ROOT/r['file'],out/(r['sha256']+'.png'))} for r in table.values()]
    pairs=[]
    b=studio.Build(lab.ROOT)
    for task in suite['tests']:
        shelf.resolve(task['lock'])
        one,two=task['variants']
        paths=[shelf.file_at(lab.ROOT,x['file']) for x in (one,two)]
        for r,p in zip((one,two),paths):
            shelf.require(wf.digest(p)==r['sha256'] and lab.encoded_audio(p)==task['qc']['audio'],'Variant changed')
        count=task['qc']['frames']
        def stack(tmp):
            pic.command(tmp,'-i',paths[0],'-i',paths[1],'-filter_complex','[0:v][1:v]hstack=inputs=2[out]',
                '-map','[out]','-map','0:a:0','-c:a','copy','-c:v','libx264','-crf','14','-preset','veryfast',
                '-threads','6','-movflags','+faststart','pair.mp4')
            pic.verify(tmp/'pair.mp4',dict(fps=[30,1],samples=count*1600),count,(1440,1280),True)
            shelf.require(lab.encoded_audio(tmp/'pair.mp4')==task['qc']['audio'],'Review audio changed')
        folder=b.stage('pair-'+task['id'],[one['sha256'],two['sha256'],1],['pair.mp4'],stack)
        pairs.append(dict(id=task['id'],mode=task['mode'],title=task['title'],question=task['question'],
                frames=count,file=(folder/'pair.mp4').relative_to(ROOT).as_posix(),hash=wf.digest(folder/'pair.mp4'),
                variants=[dict(hash=v['sha256'],value=v['value']) for v in (one,two)]))
    b.event('preview-ready',version=suite['version'])
    return dict(version=suite['version'],items=items,pairs=pairs)

def main():
    with wf.exclusive(lab.ROOT):
        d=data()
        wf.atomic(ROOT/'index.json',d)
        print(d['version'],len(d['items']),len(d['pairs']))
        template=wf.HOME/'shelf.html'
        if template.exists():
            html=template.read_text('utf-8-sig').replace('__LIBRARY__',wf.encode(d).replace('<',r'\u003c'))
            with tempfile.NamedTemporaryFile(dir=ROOT,mode='w',encoding='utf8',delete=False) as f:f.write(html)
            os.replace(f.name,ROOT/'Studio.html')
if __name__=='__main__':main()

