"""Alternate R2 direct API and R3 in-process tools over isolated copies."""
from pathlib import Path
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
OUT = HERE / 'docs/video-agent/r3'
clock = time.perf_counter


def trial(name, text):
    repo = HERE if name=='R3' else HERE.parent/'agent-r2'
    sys.path.insert(0,str(repo))
    from pipeline.quick_edit import ag, wf, Draft
    assert Path(ag.__file__).resolve().parent.parent==repo
    if name=='R3':
        from pipeline.edit_tools import Session
    base=HERE/'pipeline/agent-work'
    run=wf.read(base/'demo.json')['run']
    with tempfile.TemporaryDirectory(dir=HERE/'bench') as td:
        root=Path(td)
        for folder in ['runs','deliveries']:
            shutil.copytree(base/folder/run,root/folder/run)
        t=clock()
        if name=='R3':
            session=Session(root,run,edit=True)
            def call(op,**args):
                return session.call(op,version=session.version,**args)
            before=call('timeline')
            opened=clock()
            call('edit',shot='s02',text=text)
            edited=clock()
            segment=call('preview',start=91,end=151)
            rendered=clock()
            again=call('preview',start=91,end=151)
            hot=clock()
            call('rollback')
            restored=call('timeline')
        else:
            draft=Draft(root,run)
            before=draft.timeline()
            opened=clock()
            rev=draft.edit('s02',text,draft.version['revision'])
            edited=clock()
            segment=draft.interval(91,151,rev)
            rendered=clock()
            again=draft.interval(91,151,rev)
            hot=clock()
            draft.rollback(rev)
            restored=draft.timeline()
        done=clock()
        assert before==restored and segment is again
        return dict(sha=hashlib.sha256(segment.movie).hexdigest(),timeline=wf.key(restored),
                    seconds=dict(open=opened-t,edit=edited-opened,preview=rendered-edited,
                                 cached=hot-rendered,restore=done-hot,cycle=done-t))


def main():
    if len(sys.argv)>1:
        print(json.dumps(trial(*sys.argv[1:])))
        return
    runs=[]
    for i, row in enumerate(json.loads((OUT.parent/'optimization/results.json').read_bytes())):
        paired={}
        for name in (['R2','R3'] if i%2==0 else ['R3','R2']):
            paired[name]=json.loads(subprocess.check_output(
                [sys.executable,'-B','-X','utf8',__file__,name,row['zh']],cwd=HERE))
        assert all(paired['R2'][k]==paired['R3'][k] for k in ('timeline','sha'))
        runs.append(paired)
    totals = {name:{k:statistics.median(r[name]['seconds'][k] for r in runs)
                    for k in runs[0][name]['seconds']} for name in ['R2','R3']}
    print(totals)
    (OUT/'timing.json').write_text(json.dumps(dict(runs=runs,medians=totals),indent=2),'utf8')


if __name__=='__main__':
    main()
