"""Independent decoder check of RC UI exports. Test-only dependency: NumPy."""
from pathlib import Path
import json
import subprocess
import sys
import numpy as np

review=Path(sys.argv[1]).resolve()
demo=review.parent/'demo'
cmd=review.parent/'tools'/'ffmpeg.exe'
report=json.loads((review/'acceptance.json').read_text('utf8'))
assert report['status']=='PASS'
def ff(args):
    return subprocess.check_output([cmd,'-v','error','-nostdin',*args],timeout=180)

def audio(path,start,n):
    raw=ff(['-ss',str(start/30),'-i',path,'-t',str(n/30),'-vn','-ac','1','-ar','48000','-f','s16le','pipe:1'])
    samples=np.frombuffer(raw,'<i2').astype('float32')
    assert len(samples)==n*1600,(len(samples),n)
    return samples

def rgb(path,start,n):
    raw=ff(['-ss',str(start/30),'-i',path,'-frames:v',str(n),'-vf','scale=160:90','-an',
            '-pix_fmt','rgb24','-f','rawvideo','pipe:1'])
    return np.frombuffer(raw,'uint8').reshape(n,90,160,3)

expect={'edit':[('Dawn',60,150),('Dusk',0,300)],
        'theme':[('Field',1920,2460),('Field',9150,9660),('Field',16320,16860)]}
for name,parts in expect.items():
    total=sum(b-a for _,a,b in parts)
    assert report[name]['frames']==total
    for monitor in [True,False]:
        label=name+('Monitor' if monitor else '')
        row=report[label]
        path=review/(name+('.mov' if monitor else '.mp4'))
        off=row.get('start',0)
        length=row.get('end',total)-off
        expected=[]
        t=0
        for file,a,b in parts:
            first=max(0,off-t)
            last=min(b-a,off+length-t)
            if last>first:expected.append((demo/(file+'.mp4'),a+first,last-first))
            t+=b-a
        y=audio(path,0,length)
        v=rgb(path,0,length)
        cursor=0
        results=[]
        for file,a,n in expected:
            ref=audio(file,a,n)
            yy=y[cursor*1600:(cursor+n)*1600]
            corr=float(np.corrcoef(yy,ref)[0,1])
            diff=np.abs(rgb(file,a,n).astype('int16')-v[cursor:cursor+n]).mean(axis=(1,2,3))
            results.append(dict(source=file.stem,sourceStart=a,count=n,audioCorrelation=round(corr,6),
                                maxFrameMeanDifference=round(float(diff.max()),4)))
            assert corr>.965 and diff.max()<4,results[-1]
            cursor+=n
        row['checks']=results
        print(label,length,results,flush=True)
(review/'verified.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
