"""True 17-file export and interval equivalence using a fresh isolated job root."""
import hashlib, json, statistics, tempfile, time, wave, subprocess
from pathlib import Path
from pipeline.quick_edit import Draft, ag, wf

HERE = Path(__file__).resolve().parent
OUT = HERE/'docs/video-agent/r2'
R1 = wf.read(OUT.parent/'optimization/results.json')[0]

def ff(cwd, *args):
    return subprocess.check_output([ag.pic.FF, '-nostdin', '-v', 'error', *args], cwd=cwd)

def hashes(cwd, *args):
    raw = ff(cwd, *args, '-an', '-pix_fmt', 'yuv420p', '-fps_mode','passthrough',
             '-f','framehash','-hash','sha256','-').decode()
    rows=[r.split(',') for r in raw.splitlines() if not r.startswith('#')]
    assert all(int(r[2])==i for i,r in enumerate(rows))
    return [r[-1].strip() for r in rows]

def full_reference(root, state):
    key=next(n['key'] for n in state['nodes'] if n['id']=='assembly')
    path,=(root/'cache'/key).glob('v-*/list.txt')
    assert wf.digest(path.with_name('Bilingual.ass'))==wf.digest(root/state['package']/'Bilingual.ass')
    frames=hashes(path.parent, '-f', 'concat', '-safe','1', '-i', 'list.txt', '-vf', ag.FILTER)
    assert len(frames)==360
    return frames

def receipt(root,state,phase):
    package=root/state['package']
    files=wf.read(package/'receipt.json')['files']
    assert len(files)==17 and files==R1[phase]['verifiedFiles']
    assert all(wf.digest(package/name)==sha for name,sha in files.items())
    return dict(run=state['run'], misses=[n['id'] for n in state['nodes'] if n['status']!='hit'],files=files)

def verify(root, d, ref, start, end, save=False):
    t=time.perf_counter()
    seg=d.interval(start,end,d.version['revision'])
    a=time.perf_counter()
    hot=d.interval(start,end,d.version['revision'])
    b=time.perf_counter()
    assert hot is seg and d._last is seg
    movie=root/'check.mov'
    movie.write_bytes(seg.movie)
    frames=hashes(root,'-i',movie)
    assert len(frames)==end-start
    assert frames==ref[start:end], (start,end,[start+i for i,x in enumerate(frames) if x!=ref[start+i]][:12])
    decoded=ff(root, '-i',movie,'-map','0:a', '-f','s16le','-')
    with wave.open(str(d.package/'mix.wav')) as mix:
        mix.setpos(start*1600)
        assert mix.readframes((end-start)*1600)==decoded
    assert len(decoded)==(end-start)*1600*4
    if save:
        (OUT/'cut.mov').write_bytes(seg.movie)
    row=dict(start=start,end=end,revision=seg.revision,cold=a-t,hot=b-a,bytes=len(seg.movie),
             frames=len(frames),frameHash=wf.key(frames),samples=len(decoded)//4,
             pcmSha256=hashlib.sha256(decoded).hexdigest(),movieSha256=wf.digest(movie))
    print(start,end, round(a-t,3),round(b-a,3),row['samples'],flush=True)
    return row

def main(root):
    root.mkdir(exist_ok=True)
    start=time.perf_counter()
    state=ag.run(wf.read(wf.HOME/'agent-examples.json')[0],root=root)
    data={'baseSeconds':time.perf_counter()-start,'base':receipt(root,state,'cold')}
    assert len(data['base']['misses'])==25
    ref=full_reference(root,state)
    d=Draft(root,state['run'])
    if d.version['changes']:
        d.rollback(d.version['revision'])
    start=time.perf_counter()
    rev=d.edit('s02',R1['zh'],d.version['revision'])
    edit=d.export(rev)
    data.update(editSeconds=time.perf_counter()-start,edited=receipt(root,edit,'edit'))
    assert data['edited']['misses']==R1['edit']['misses']
    changed=full_reference(root,edit)
    assert changed[180]!=ref[180] and changed[:120]==ref[:120] and changed[240:]==ref[240:]
    frozen={k:wf.digest(k) for k in root.glob('runs/*/state.json')}
    rows=[]
    for a,b in [(0,1),(0,90),(90,270),(270,360),(359,360),(119,121),(239,241),
                (120,240),(91,151),(211,271),(91,151),(211,271),(91,151),(211,271)]:
        rows.append(verify(root,d,changed,a,b,a==91 and len(rows)==8))
    data['cases']=rows
    for start in (91,211):
        runs=[r for r in rows if r['start']==start]
        assert len({r['frameHash'] for r in runs})==len({r['pcmSha256'] for r in runs})==1
        data[str(start)]={key:statistics.median(r[key] for r in runs) for key in ('cold','hot')}
    d.rollback(rev)
    data['restored']=verify(root,d,ref,91,151)
    assert data['restored']['frameHash']!=rows[8]['frameHash']
    assert data['restored']['pcmSha256']==rows[8]['pcmSha256']
    assert frozen=={k:wf.digest(k) for k in root.glob('runs/*/state.json')}
    data['return']=receipt(root,d.export(d.version['revision']),'return')
    assert data['return']['misses']==[]
    wf.atomic(OUT/'matrix.json',data)
    print('MATCH',data['91'],data['211'],flush=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=HERE/'bench') as work:
        main(Path(work))
