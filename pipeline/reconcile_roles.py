"""Reconcile F3 receipts against the pinned F2 handoffs, QA inputs and the local Skill."""
from . import accept_roles as qa,skill_gate as gate,roles as r,voiceflow as wf
from .executor import check

def main():
    d=qa.VERIFY
    suite=gate.suite()
    def read(name):return wf.read(d/(name+'.json'))
    verified=read('verified')
    check(verified['protected']==qa.protected() and verified['suite']==suite['version'],'protected drift')
    browser=read('browser')
    check(browser['source']==wf.digest(r.ROOT/'Review.html') and browser['status']=='PASS-ROLES'
        and browser['image']==wf.digest(d/'screen.png') and browser['suite']==suite['version']
        and browser['sessionsImported']==0,'browser verification')
    check(read('assessment')==gate.evaluate(suite,[]) and not read('assessment')['promoted'],'preference contamination')
    check(read('synthetic-check')['verifiedSessions']==0 and len(read('synthetic-check')['rejected'])==1,'simulated ballot')
    traces=read('dispatch')
    for topic in r.PINS:
        check(len(traces[topic])==8 and traces[topic][-1]['roles']==['technical'],'dispatch')
        check(all(not x['writes'] and not x['callsExternal'] and not x['promoted'] for x in traces[topic]),'write')
        check(len(read('denied')[topic])==47 and all(x['denied'] for x in read('denied')[topic]),'unauthorized')
        check({tuple(x['targets']) for x in read('faults')[topic]}=={('motion/reveal',),('caption/roots',)},'faults')
        check(read('roles')[topic]['quality']['result']['passed'],'quality')
    reg=(d/'regression.txt').read_text('utf-8-sig')
    check('Ran 151 tests' in reg and reg.strip().endswith('OK'),'tests')
    files={p.name:wf.digest(p) for p in d.iterdir() if p.is_file() and p.name!='final.json'}
    wf.atomic(d/'final.json',dict(tests=151,comparisons=8,verifiedSessions=0,syntheticSessionsCounted=0,
        promotion='hold',preserved=True,suite=suite['version'],evidence=files,
        dispatchTraces=16,roleDenials=94,externalCalls=0,billedFen=0,defaultChanged=False,
        humanReview=['blind comparisons and counterexamples','voice and mix','Resolve import in separate project if authorized']))
    print('F3 receipts verified',len(files))
if __name__=='__main__':main()
