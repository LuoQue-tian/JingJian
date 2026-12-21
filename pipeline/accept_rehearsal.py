"""Offline recovery proof. Every destructive fault targets a disposable G2 sandbox."""
import os,sys,shutil,tempfile,subprocess,concurrent.futures,json
from pathlib import Path
from . import rehearsal as sim,offline_draft as d
from .offline_draft import require
VERIFY=d.ROOT/'verification'
def no_network(event,args):
    if event.startswith('socket.'):raise AssertionError('G2 network disabled')
def evidence_copy(root,topic):
    base=root/'evidence'
    for name in ['verification/final.json',*[topic+'/'+f for f in ('report.json','edges.jpg','captions.jpg')]]:
        path=base/name;path.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(d.G1/name,path)
    return base
def child():
    # Fail this short-lived process with an open transaction, never the parent.
    path=Path(sys.argv[2]).resolve()
    require(path.is_relative_to(VERIFY.resolve()) and path.name.startswith('qa-'),'只在测试目录模拟中断')
    topic,stage=sys.argv[3:5]
    require(topic in d.TOPICS and stage in ('uncommitted','committed'),'无效测试')
    store=sim.Ledger(path/stage,path/'evidence')
    def stop(at):
        if at==stage:os._exit(73)
    store.simulate(store.head(topic),stop)
    raise AssertionError('没有发生中断')
def rejected(work):
    try:work()
    except d.Halt as exc:return str(exc)
    raise AssertionError('should have been rejected')
def run(topic,root):
    e=evidence_copy(root,topic)
    result={'topic':topic,'isolated':True,'externalUse':'blocked','realPlatform':False,'simulatedOnly':True}
    for stage in ['uncommitted','committed']:
        store=sim.Ledger(root/stage,e)
        ident=store.register(topic)
        childRun=subprocess.run([sys.executable,'-B','-X','utf8','-m','pipeline.accept_rehearsal',
                'worker',root,topic,stage],cwd=d.HERE.parent,timeout=45)
        require(childRun.returncode==73,'未完成预期的子进程中断')
        fresh=sim.Ledger(root/stage,e)
        before=fresh.trace(ident)
        require(before['effects']==int(stage=='committed'),'事务状态不正确')
        first=fresh.simulate(ident)
        again=sim.Ledger(root/stage,e).simulate(ident)
        require(first==again and first['platformReceipt'] is None,'重复结果不一致')
        trace=fresh.trace(ident)
        require(trace['effects']==1 and sum(x['event']=='simulated' for x in trace['events'])==1,'重复写入')
        result[stage]=dict(before=before,after=trace,exit=childRun.returncode)
    db=root/'checks'
    store=sim.Ledger(db,e)
    ident=store.register(topic)
    def fail(stage):
        if stage=='uncommitted':raise OSError('synthetic offline failure')
    try:store.simulate(ident,fail)
    except OSError:pass
    else:raise AssertionError('故障未触发')
    require(store.trace(ident)['effects']==0,'故障未回滚')
    first=sim.Ledger(db,e).simulate(ident)
    require(first['simulated'] and first['submission'] is False and first['platformReceipt'] is None,'模拟边界')
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        repeats=list(pool.map(lambda _:sim.Ledger(db,e).simulate(ident),range(12)))
    require(all(x==first for x in repeats) and store.trace(ident)['effects']==1,'并发重复')
    result['retry']=store.trace(ident)
    result['concurrentRepeats']=len(repeats)
    denied={}
    # All of these must also block a previously cached operation.
    receipt=e/topic/'report.json'
    original=receipt.read_bytes()
    receipt.rename(root/'held')
    denied['missing']=rejected(lambda:store.simulate(ident))
    receipt.write_bytes(b'{}')
    denied['wrong-evidence']=rejected(lambda:store.simulate(ident))
    receipt.write_bytes(original)
    snap=store.snap/ident
    file=snap/'draft.json'
    raw=file.read_bytes()
    changed=json.loads(raw);changed['video']['sha256']='0'*64;file.write_bytes(d.dump(changed))
    denied['wrong-video']=rejected(lambda:store.simulate(ident))
    changed=json.loads(raw);changed['publishable']=True;file.write_bytes(d.dump(changed))
    denied['forged-approval']=rejected(lambda:store.simulate(ident))
    file.write_bytes(raw)
    for f in ('English.srt','Cover.svg','blockers.json'):
        old=(snap/f).read_bytes();(snap/f).write_bytes(b'changed')
        denied[f]=rejected(lambda:store.simulate(ident))
        (snap/f).write_bytes(old)
    for state,expires in [('revoked',None),('deadline','2001-01-01T00:00:00+00:00')]:
        with store.transaction() as conn:
            conn.execute('INSERT OR REPLACE INTO restrictions VALUES(?,?,?)',(ident,state,expires))
        denied['expired' if state=='deadline' else state]=rejected(lambda:store.simulate(ident))
        rejected(lambda:store.current(ident))
    # These are fabricated restrictions in an isolated fixture, never a source of permission.
    with store.transaction() as conn:conn.execute('DELETE FROM restrictions WHERE version=?',(ident,))
    require(store.simulate(ident)==first,'重核后意外重复')
    new=store.register(topic,d.COPY[topic][0]+'（标题对照）',ident)
    require(new!=ident and store.head(topic)==new,'新版标识未变')
    denied['obsolete-version']=rejected(lambda:store.simulate(ident))
    denied['stale-edit']=rejected(lambda:store.register(topic,'旧会话',ident))
    current=store.simulate(new)
    require(current['operation']!=first['operation'] and current['externalUse']=='blocked','错误复用')
    require(store.trace(new)['effects']==store.trace(ident)['effects']==1,'历史串写')
    require((snap/'draft.json').read_bytes()==raw,'旧草稿被覆盖')
    result['denied']=denied
    result['versions']=dict(old=store.trace(ident),new=store.trace(new))
    return result
def main():
    VERIFY.mkdir(parents=True,exist_ok=True)
    snapshots={t:d.evidence(t)[1] for t in d.TOPICS}
    report={}
    for t in d.TOPICS:
        with tempfile.TemporaryDirectory(dir=VERIFY,prefix='qa-') as td:
            report[t]=run(t,Path(td))
            print(t,len(report[t]['denied']),'blocked',flush=True)
    require(snapshots=={t:d.evidence(t)[1] for t in d.TOPICS},'G1 证据变化')
    d.atomic(VERIFY/'simulation.json',d.dump(dict(cases=report,unchangedG1=snapshots,externalCalls=0,charges=0,
        source='G1-only',mode='local-simulator',realReceipt=None,authorization='not-granted',publishable=False)))
if __name__=='__main__':
    sys.addaudithook(no_network)
    if len(sys.argv)>1 and sys.argv[1]=='worker':child()
    else:main()
