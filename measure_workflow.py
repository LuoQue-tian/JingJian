"""Same-machine offline measurements. Each trial runs from an independent cache."""
import json,sys,time,subprocess,copy,os,contextlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
TEXTS=['月亮被它遮住了。','它挡住了月亮。','它让月亮隐去。']
def one(repo,root,phase):
    sys.path.insert(0,str(repo))
    started=time.perf_counter()
    from pipeline import agent_production as ag
    imported=time.perf_counter()-started
    script=ag.wf.read(ag.wf.HOME/'agent-examples.json')[0]
    def do(case,doc):
        nodes=[];start=time.perf_counter()
        def listen(state,n,total,current):
            nodes.append([current,time.perf_counter()-start])
        # Same desktop path, including the extra preflight where applicable.
        if repo.name=='accepted':ag.plan(doc)
        with contextlib.redirect_stdout(sys.stderr):
            r=ag.run(doc,root=root,progress=listen)
        elapsed=time.perf_counter()-start
        stages={'planning':nodes[0][1]}
        for (k,a),(_,b) in zip(nodes,nodes[1:]):
            kind=k.split('/')[0]
            stages[kind]=stages.get(kind,0)+b-a
        # The ready notification follows handoff and acceptance.
        stages['handoff_and_verify']=stages.pop('handoff')
        package=root/r['package']
        result=dict(phase=case,seconds=elapsed,importSeconds=imported,stages=stages,
              nodes=len(r['nodes']),misses=[n['id'] for n in r['nodes'] if n['status']!='hit'],
              media=r['media'],package=str(package),files=ag.wf.read(package/'receipt.json')['files'],run=r['run'],plan=r['plan'])
        (root/(case+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
        print(root.name,case,round(elapsed,3),len(result['misses']),flush=True)
    if phase=='reopen':
        do('reopen',script);return
    if phase!='repair':
        do('cold',script)
        do('warm',script)
    doc=copy.deepcopy(script)
    doc['lines'][1][1]=TEXTS[int(root.name[-1])-1]
    do('edit',doc)
    do('return',script)
def main():
    if len(sys.argv)==5:return one(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    side=sys.argv[1]
    repo=HERE/'bench/accepted' if side=='accepted' else HERE
    for i in range(1,4):
        root=HERE/'bench'/(side+str(i));root.mkdir(exist_ok=False)
        for phase in ('produce','reopen'):
            start=time.perf_counter()
            with (root/'tasks.log').open('a',encoding='utf8') as log:
                subprocess.run([sys.executable,'-B','-X','utf8',__file__,'worker',str(repo),str(root),phase],
                    check=True,stderr=log,cwd=repo)
            (root/(phase+'.wall')).write_text(str(time.perf_counter()-start))
if __name__=='__main__':main()
