"""Local F2 integration checks. All state and mutations stay under verification."""
import copy,sys,tempfile,shutil,subprocess,json,re,wave
from pathlib import Path
import numpy as np
import xml.etree.ElementTree as ET
from . import executor as ex,planner as pl,voiceflow as wf,picture as pic
from .executor import check
root=ex.ROOT/'verification'/'release'
store=pl.Plans(ex.FIXTURES)
changes=pl.Plans(root/'changes')
def compact(rec):
    return dict(plan=rec['plan'],attempt=rec['attempt'],package=rec.get('package'),
            hits=sum(n['status']=='hit' for n in rec['nodes']),
            built=[n['id'] for n in rec['nodes'] if n['status']=='built'],
            repaired=[n['id'] for n in rec['nodes'] if n['status']=='repaired'])
def inspect_package(folder,plan):
    b=plan['brief'];topic=b['topic'];duration=b['duration']
    film=folder/(topic+'.mp4')
    review=wf.read(folder/'review.json')
    check(wf.digest(film)==review['sha256'] and review['decode'],'preview hash')
    check(review['frames']==duration*30,'frames')
    refs=ET.parse(folder/'timeline.fcpxml')
    check(len(refs.findall('.//media-rep'))==7,'timeline refs')
    check(all((folder/a.attrib['src']).is_file() for a in refs.findall('.//media-rep')),'missing media')
    check(sum(int(a.attrib['duration'][:-1]) for a in refs.findall('.//spine/asset-clip'))==duration,'timeline duration')
    for name in ('voice','music','sfx','mix'):
        with wave.open(str(folder/(name+'.wav'))) as w:
            check(w.getparams()[:4]==(2,2,48000,48000*duration),name)
            vals=np.frombuffer(w.readframes(w.getnframes()),'<i2')
            check(10<np.max(np.abs(vals.astype(int)))<32767,name+' peak')
    cues=wf.read(folder/'timings.json')
    check(len(cues)==4,'cue count')
    previous=0
    for cue,s in zip(cues,b['shots'],strict=True):
        check(previous<=cue['start']<cue['stop']<=cue['until']==previous+s['seconds']*48000,'voice overrun')
        previous=cue['until']
    for lang,k in [('English','en'),('Chinese','zh')]:
        lines=(folder/(lang+'.srt')).read_text('utf8').strip().split('\n\n')
        for part,cue in zip(lines,cues,strict=True):
            check(part.splitlines()[2]==cue[k],'caption mismatch')
            bounds=part.splitlines()[1].split(' --> ')
            def ms(x):
                h,m,s,f=map(int,re.split('[:,]',x))
                return 1000*(h*3600+m*60+s)+f
            check(ms(bounds[0])*48<=cue['start']<cue['stop']<=ms(bounds[1])*48<=cue['until'],'caption window')
    return dict(topic=topic,frames=duration*30,samples=duration*48000,sha256=wf.digest(film),
                spokenSeconds=[round((x['stop']-x['start'])/48000,3) for x in cues],
                verified=['stems','voice-windows','SRT','timeline-refs','timeline-duration','preview-hash'])
def compare(a,b,topic,t):
    def get(folder):
        return subprocess.check_output([pic.FF,'-v','error','-ss',str(t),'-i',folder/(topic+'.mp4'),
                '-frames:v','1','-vf','scale=360:640','-f','rawvideo','-pix_fmt','rgb24','pipe:1'])
    frames=[np.frombuffer(get(f),np.uint8).reshape(640,360,3).astype(float) for f in (a,b)]
    delta=abs(frames[0]-frames[1])
    return dict(art=float(delta[75:450].mean()),captions=float(delta[490:610].mean()))
def run():
    report={}
    pause=wf.read(root/'pause.json')
    resume=wf.read(root/'resumed.json')
    check(pause['status']=='paused' and len(pause['nodes'])==12 and pause['attempt']!=resume['attempt'],'interruption')
    check(all(n['status']=='hit' and n['path']==p['path'] for p,n in zip(pause['nodes'],resume['nodes'])),'resume')
    report['firstResume']=dict(paused=compact(pause),resumed=compact(resume))
    report['topics']={}
    for topic,key in ex.ORIGINAL.items():
        plan=store.reopen(key)
        base=ex.run(store,key,root)
        initial=compact(base)
        a=root/base['package']
        original=inspect_package(a,plan)
        originalHash=ex.inventory(a)
        repeat=ex.run(store,key,root)
        check(compact(repeat)['hits']==31,'warm path')
        delivery=root/'final'/topic
        if delivery.exists():
            check(ex.inventory(delivery)==originalHash,'old delivery differs')
        else:shutil.copytree(a,delivery)
        ex.activate(root,key)
        trials={}
        for kind in ('visual','subtitle'):
            b=copy.deepcopy(plan['brief'])
            if kind=='visual':b['shots'][1]['direction']+=' 小幅上移'
            else:b['shots'][0]['zh']='树枝被风压弯，接着会怎样？' if topic=='Resilient' else '信号出现，消失，又再度出现。'
            alt=pl.compile_plan(b)
            changes.save(b,alt['id'])
            expected=pl.change(plan,alt)
            rec=ex.run(changes,alt['id'],root)
            result=compact(rec)
            # On reruns, also compare physical cache identities against the baseline.
            rebuilt=[x['id'] for x,y in zip(rec['nodes'],base['nodes']) if x['key']!=y['key']]
            check(rebuilt==expected['affected'] and len(rebuilt)==5,'unexpected ripple')
            out=root/rec['package']
            inspect_package(out,alt)
            for stem in ('voice','music','sfx','mix'):
                check(wf.digest(a/(stem+'.wav'))==wf.digest(out/(stem+'.wav')),'audio drift')
            delta=compare(a,out,topic,8 if kind=='visual' else 2)
            check(delta['art' if kind=='visual' else 'captions']>.1,'no visible edit')
            check(delta['captions' if kind=='visual' else 'art']<.4,'other region changed')
            ex.activate(root,alt['id']);ex.activate(root,key)
            check(wf.read(root/(topic+'.json'))['plan']==key and ex.inventory(a)==originalHash,'rollback')
            trials[kind]=dict(expected=expected['affected'],actual=rebuilt,receipts=result,pixelDelta=delta,rollback=True)
        report['topics'][topic]=dict(media=original,baseline=initial,warm=compact(repeat),trials=trials)
        wf.atomic(root/'progress.json',report)
    with tempfile.TemporaryDirectory(dir=root) as td:
        lab=Path(td)
        for n in base['nodes']:
            shutil.copytree(root/n['path'],lab/n['path'])
        victim=next(x for x in base['nodes'] if x['id']=='motion/reveal')
        (lab/victim['path']/'clip.mp4').write_bytes(b'damaged test copy')
        recovered=ex.run(store,key,lab)
        r=compact(recovered)
        check(r['hits']==30 and r['repaired']==['motion/reveal'],'repair')
        restored=next(x for x in recovered['nodes'] if x['id']==victim['id'])
        check(ex.inventory(lab/restored['path'])==ex.inventory(root/victim['path']),'repair drift')
        report['repair']=dict(hits=r['hits'],repaired=r['repaired'],hashRestored=True)
    # Retain the first set of measured branch builds when a fully warm run is repeated.
    target=root/'accept.json'
    if target.exists():
        wf.atomic(root/'repeat.json',report)
    else:wf.atomic(target,report)
    print('F2 accepted',flush=True)
if __name__=='__main__':run()
