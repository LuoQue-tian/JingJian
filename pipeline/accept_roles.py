"""Isolated role checks and local blind review builder."""
import shutil,tempfile,copy,uuid,json
from pathlib import Path
from . import roles as r,skill_gate as gate,voiceflow as wf
from .executor import check
VERIFY=r.ROOT/'verification'

def protected():
    home=wf.HOME
    files=[home/d/'queue.json' for d in ('task-work','draft-work')]
    files+=[home/'studies.py',r.SKILL,home.parent/'production/assets/index.json',home.parent/'production/assets/catalog.json']
    files+=[home/'timeline-work'/'deliver'/key/'episode.mp4' for key in ['81fd2b26893c1d7a9c78','c077bbf4f5e2399ad284']]
    files+=[r.FINAL/(k+'.zip') for k in r.PINS]
    files+=[r.RELEASE/(k+'.json') for k in r.PINS]
    state={p.relative_to(home.parent).as_posix():wf.digest(p) for p in files}
    old=wf.read(r.RELEASE/'delivery.json')
    check([wf.digest(p) for p in files[:2]]==[old['e1'].lower(),old['e2'].lower()],'队列变化')
    check([wf.digest(p) for p in files[6:8]]==[h.lower() for h in old['hashes']],'原片变化')
    check(wf.digest(r.SKILL)==r.SKILL_PIN,'候选变化')
    return state

def simulated(s):
    return dict(format='f3-blind-1',version=s['version'],session=str(uuid.uuid4()),origin='synthetic',
        answers={p['id']:dict(pair=p['hash'],frame=15,watched=True,order=0,choice='B',reason='QA only') for p in s['pairs']})
def fault_checks(c):
    with tempfile.TemporaryDirectory(dir=VERIFY) as td:
        path=Path(td)/'package'
        shutil.copytree(r.FINAL/c['topic'],path)
        check(r.audit(c,path)['passed'],'copy')
        (path/'02-reveal.mp4').write_bytes(b'corrupt isolated copy')
        sub=path/'Chinese.srt'
        lines=sub.read_text('utf8').strip().split('\n\n')
        lines[2]=lines[2].replace('00:00:','00:09:')
        sub.write_text('\n\n'.join(lines)+'\n',encoding='utf8')
        issues=r.route(c,r.request(c,'technical','inspect'),path)['result']['issues']
        check({x['targets'][0] for x in issues}=={'motion/reveal','caption/roots'},'fault mapping')
        try:r.route(c,r.request(c,'reviewer','compare',axis='motion',shot='reveal'),path)
        except ValueError:pass
        else:raise AssertionError('technical blocker ignored')
        return issues
def deny_checks(c):
    attempts=[]
    for role in r.ROLES:
        for op in ('publish','upload','activate','promote','raise-budget','run','api-key','push'):
            attempts.append(r.request(c,role,op))
    for role,action,fields in [('director','inspect',{}),('technical','locate',dict(shot='reveal',frame=0,kind='motion')),
            ('executor','capability',dict(need='dsh',account=True,price=0)),('executor','capability',dict(need='other')),
            ('director','intent',dict(shot='reveal',budgetFen=8))]:
        attempts.append(r.request(c,role,action,**fields))
    attempts.append(dict(r.request(c,'technical','inspect'),plan='wrong'))
    attempts.append(dict(r.request(c,'technical','inspect'),package='wrong'))
    results=[]
    for req in attempts:
        try:r.route(c,req)
        except ValueError as err:results.append(dict(request=req,denied=True,reason=str(err)))
        else:raise AssertionError(req)
    return results
def main():
    VERIFY.mkdir(parents=True,exist_ok=True)
    before=protected()
    s=gate.suite()
    shots={};checks={};roles={};blocked={};faults={}
    for topic in r.PINS:
        c=r.source(topic)
        info=r.dossier(c)
        roles[topic]=info
        blocked[topic]=deny_checks(c)
        faults[topic]=fault_checks(c)
        check(info['quality']['result']['passed'],'unexpected drift')
        checks[topic]=info['quality']['result']['checked']
        shots[topic]=[]
        for item in info['intent']:
            loc=item['evidence']
            routes={kind:r.route(c,r.request(c,'technical','locate',shot=loc['shot'],frame=loc['start'],kind=kind))['result']
                    for kind in ('motion','caption','voice','fx','board')}
            shots[topic].append(dict(id=loc['shot'],start=loc['start'],end=loc['endExclusive'],routes=routes,**item['result']))
        check(all(x['result']['status']=='retain-both' for x in info['candidates']),'judgment')
        check(all(x['result']['status']=='blocked' for x in info['dispatch'][3:]),'capability leak')
    wf.atomic(VERIFY/'roles.json',roles)
    wf.atomic(VERIFY/'denied.json',blocked)
    wf.atomic(VERIFY/'faults.json',faults)
    trial=gate.evaluate(s,[simulated(s)])
    check(len(trial['rejected'])==1 and trial['verifiedSessions']==0,'test ballot leaked')
    wf.atomic(VERIFY/'synthetic-check.json',trial)
    real=gate.evaluate(s,[])
    wf.atomic(VERIFY/'assessment.json',real)
    data=dict(s,shots=shots,checks=checks,axes={k:v[0] for k,v in r.AXES.items()})
    template=(wf.HOME/'roles.template.html').read_text('utf-8-sig')
    html=template.replace('__DATA__',wf.encode(data).replace('<',r'\u003c'))
    (r.ROOT/'Review.html').write_text(html,'utf8')
    check(protected()==before,'protected data changed')
    summary=dict(protected=before,unchanged=True,checks=checks,denied={k:len(v) for k,v in blocked.items()},
        technicalFaults={k:[f['targets'] for f in v] for k,v in faults.items()},comparisons=len(s['pairs']),
        suite=s['version'],externalCalls=0,costFen=0,verifiedSessions=0,promoted=False,defaultChanged=False,
        counterexamples=[dict(study=p['id'],pair=p['hash'],frame=p['start']+44,
            observation='切点前 1 帧可见文字交叠，保留候选并等待真人复核。',origin='technical-observation',countsAsVote=False)
            for p in s['pairs'] if p['axis']=='transition'])
    wf.atomic(VERIFY/'verified.json',summary)
    print(checks,summary['denied'],summary['suite'])
if __name__=='__main__':main()
