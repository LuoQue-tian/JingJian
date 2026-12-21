import unittest,tempfile,copy,shutil
from pathlib import Path
from . import roles as r,skill_gate as gate,accept_roles as qa,voiceflow as wf

class Roles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case=r.source('Resilient')
        cls.s=gate.suite()
    def test_packages(self):
        for name in r.PINS:
            c=r.source(name)
            self.assertTrue(r.audit(c)['passed'])
            self.assertEqual(c['package'],r.PINS[name])
    def test_authority(self):
        for c in [self.case,r.source('Intermittent')]:
            checks=qa.deny_checks(c)
            self.assertEqual(len(checks),47)
            self.assertTrue(all(x['denied'] for x in checks))
    def test_director(self):
        c=self.case
        x=r.route(c,r.request(c,'director','intent',shot='roots'))
        self.assertEqual(x['evidence']['start'],330)
        self.assertFalse(x['executed'])
    def test_localization(self):
        c=self.case
        x=r.route(c,r.request(c,'technical','locate',shot='reveal',frame=329,kind='motion'))
        self.assertEqual(x['result']['impacted'],['motion/reveal','assembly','review','handoff'])
        self.assertEqual(x['evidence']['localFrame'],179)
        for i in [-1,True,330]:
            with self.assertRaises(ValueError):r.route(c,r.request(c,'technical','locate',shot='reveal',frame=i,kind='motion'))
    def test_srt_newlines_and_clip(self):
        for c in [self.case,r.source('Intermittent')]:
            self.assertEqual(len(qa.fault_checks(c)),2)
    def test_untrusted_path(self):
        with tempfile.TemporaryDirectory() as td:
            x=r.audit(self.case,Path(td))
            self.assertFalse(x['passed'])
            self.assertEqual(len(x['issues']),18)
    def test_dsh(self):
        x=r.capability(self.case,'dsh')
        self.assertEqual(x['status'],'blocked')
        self.assertEqual(len(x['missing']),3)
        self.assertIsNone(x['priceFen'])
        self.assertFalse(x['fallback'])
    def test_unknown_capability(self):
        with self.assertRaises(ValueError):r.capability(self.case,'paid')
        self.assertEqual(r.capability(self.case,'new-topic')['status'],'blocked')
        self.assertEqual(r.capability(self.case,'resolve-import')['status'],'blocked')
    def test_aesthetic_conflict(self):
        c=self.case
        for k in r.AXES:
            self.assertEqual(r.route(c,r.request(c,'reviewer','compare',shot='reveal',axis=k))['result']['status'],'retain-both')
    def test_variable_scope(self):
        self.assertEqual(len(self.s['pairs']),8)
        for p in self.s['pairs']:
            self.assertNotEqual(p['baselineRaw'],p['candidateRaw'])
            if p['axis']=='transition':self.assertEqual(p['changed'],[37,52])
            if p['axis']=='motion':
                self.assertGreater(p['changed'][0],0)
                self.assertLess(p['changed'][1],p['frames']-1)
    def test_zero(self):
        result=gate.evaluate(self.s,[])
        self.assertFalse(result['promoted'])
        self.assertEqual(result['verifiedSessions'],0)
        self.assertTrue(all(x['status']=='hold' for x in result['axes'].values()))
    def test_synthetic_even_if_claimed(self):
        doc=qa.simulated(self.s)
        proof=dict(version=self.s['version'],skill=r.SKILL_PIN,sessions={doc['session']:dict(
            export=wf.key(doc),verifiedHuman=True,blind=True,witness='QA',reviewer='QA')})
        ret=gate.evaluate(self.s,[doc],proof)
        self.assertEqual(len(ret['rejected']),1)
        self.assertEqual(ret['verifiedSessions'],0)
    def test_unverified(self):
        d=dict(qa.simulated(self.s),origin='browser-unverified')
        result=gate.evaluate(self.s,[d,d])
        self.assertEqual(len(result['pending']),1)
        self.assertEqual(result['verifiedSessions'],0)
        spoof=dict(d,verifiedHuman=True)
        self.assertEqual(len(gate.evaluate(self.s,[spoof])['rejected']),1)
    def test_conflicting_session(self):
        doc=dict(qa.simulated(self.s),origin='browser-unverified')
        other=copy.deepcopy(doc)
        next(iter(other['answers'].values()))['choice']='A'
        x=gate.evaluate(self.s,[doc,other])
        self.assertEqual(x['verifiedSessions'],0)
        self.assertEqual(len(x['rejected']),1)
    def test_bad_vote(self):
        for field,value in [('frame',-1),('reason',''),('order',True),('pair','wrong'),('choice',''),('watched',False)]:
            d=dict(qa.simulated(self.s),origin='browser-unverified')
            next(iter(d['answers'].values()))[field]=value
            self.assertTrue(gate.evaluate(self.s,[d])['rejected'])
    def test_assignment(self):
        d=dict(qa.simulated(self.s),origin='browser-unverified')
        for choice,order,expected in [('A',1,'candidate'),('A',0,'baseline'),('B',0,'candidate'),('tie',0,'tie')]:
            next(iter(d['answers'].values())).update(choice=choice,order=order)
            self.assertEqual(gate.validate(d,self.s)[1][0]['choice'],expected)
    def test_version_mismatch(self):
        d=dict(qa.simulated(self.s),origin='browser-unverified',version='other')
        self.assertTrue(gate.evaluate(self.s,[d])['rejected'])
        with self.assertRaises(ValueError):gate.evaluate(self.s,[],dict(version='other'))
    def test_cross_topic_and_regression(self):
        # Pure policy tests. No document or human session is created.
        for axis in r.AXES:
            counts={topic+'-'+axis:dict(candidate=2,baseline=1) for topic in r.PINS}
            for c in ['regression',None]:
                self.assertEqual(gate.decision(axis,counts,c)['status'],'hold')
            d=gate.decision(axis,counts,'checked')
            self.assertEqual(d['status'],'manual-review-only')
            self.assertFalse(d['promoted'])
            counts['Intermittent-'+axis]={'candidate':1,'tie':1}
            self.assertEqual(gate.decision(axis,counts,'checked')['status'],'hold')
if __name__=='__main__':unittest.main()
