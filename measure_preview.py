"""Compare local previews to the accepted full filter path before lossy encoding."""
import hashlib, json, time, sys, tempfile, subprocess, statistics as st
from pathlib import Path
from measure_workflow import TEXTS, HERE

def sample(root, text):
    from pipeline.quick_edit import Draft, ag, wf
    from PIL import Image
    start = time.perf_counter()
    base = wf.read(root / 'cold.json')
    d = Draft(root, base['run'])
    opened = time.perf_counter()
    assert not d.version['changes']
    rev = d.edit('s02', text, d.version['revision'])
    saved = time.perf_counter()
    img = d.preview('s02')
    shown = time.perf_counter()
    d.rollback(rev)
    done = time.perf_counter()
    assert Draft(root, base['run']).shot('s02')['zh'] == '它遮住了月亮。'
    return img, dict(open=opened-start,save=saved-opened,render=shown-saved,
                     toFrame=shown-start,rollback=done-shown,cycle=done-start)

def reference(old, phase, at):
    from pipeline.quick_edit import ag,wf
    from PIL import Image
    rec = wf.read(old / (phase+'.json'))
    state = wf.read(old/'runs'/rec['run']/'state.json')
    key = next(n['key'] for n in state['nodes'] if n['id']=='assembly')
    assembly, = (old/'cache'/key).glob('v-*/list.txt')
    assert wf.digest(assembly.with_name('Bilingual.ass')) == rec['files']['Bilingual.ass']
    filt = (HERE/'bench/accepted/pipeline/agent_production.py').read_text('utf8').split("'-vf','scale=",1)[1].split("'",1)[0]
    assert ag.FILTER == 'scale='+filt
    with tempfile.TemporaryDirectory(dir=HERE/'bench') as td:
        target=Path(td)/'check.png'
        ag.pic.command(assembly.parent,'-f','concat','-safe','1','-i','list.txt',
                       '-vf',ag.FILTER+rf',select=eq(n\,{at})','-fps_mode','passthrough',
                       '-frames:v','1','-threads','1',target)
        with Image.open(target) as ref:
            return ref.convert('RGB')

def main():
    from pipeline.quick_edit import ag,wf,Draft
    from PIL import Image
    evidence=HERE/'docs/video-agent/optimization'
    evidence.mkdir(exist_ok=True,parents=True)
    result=[]
    for i,text in enumerate(TEXTS,1):
        paths=[HERE/'bench'/f'{s}{i}' for s in ['accepted','optimized']]
        old,new=paths
        row={'zh':text}
        for phase in ('cold','warm','reopen','edit','return'):
            a,b=[wf.read(r/(phase+'.json')) for r in paths]
            assert a['media']==b['media'] and a['files']==b['files'] and a['misses']==b['misses'] and a['plan']==b['plan'],phase
            assert phase!='edit' or len(a['misses'])==5
            row[phase]=dict(seconds=[a['seconds'],b['seconds']],stages=[a['stages'],b['stages']],
               misses=a['misses'],verifiedFiles=a['files'],media=a['media'],runs=[a['run'],b['run']])
        row['reopenWall']=[float((p/'reopen.wall').read_text()) for p in paths]
        row['coldPlusImport']=[sum(wf.read(p/'cold.json')[k] for k in ['importSeconds','seconds']) for p in paths]
        img,row['interactive']=sample(new,text)
        ref=reference(old,'edit',180)
        assert img.size==(1080,1920) and img.tobytes()==ref.tobytes()
        row['pixelSha256']=hashlib.sha256(ref.tobytes()).hexdigest()
        if i==1:
            d=Draft(new,row['cold']['runs'][1])
            for j,shot in enumerate(d.timeline()):
                before=d.preview(shot['id'])
                assert before.tobytes()==reference(old,'cold',j*120+60).tobytes()
                if j==1:
                    assert before.tobytes()!=img.tobytes()
                    for name,picture in [('before',before),('after',img)]:
                        picture.save(evidence/(name+'.png'))
            row['baseMatchedFrames']=[60,180,300]
        result.append(row)
        print(i,row['interactive'],flush=True)
    wf.atomic(evidence/'results.json',result)
    for key in ('cold','warm','reopen','edit','return'):
        print(key, [round(st.median(r[key]['seconds'][i] for r in result),4) for i in range(2)])
    print('complete', [st.median(sum(r[key]['seconds'][i] for key in ('cold','edit','return')) for r in result) for i in range(2)])
    for key in result[0]['interactive']:
        print(key,st.median(r['interactive'][key] for r in result))
if __name__=='__main__':main()
