"""Native Resolve evidence and offline production contract tests."""
import unittest,copy,json,tempfile
from pathlib import Path
from . import verify_resolve_bridge as verify,resolve_bridge as bridge,agent_production as ag,voiceflow as wf
class ResolveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=bridge.ROOT/'Resilient';cls.expected=wf.read(cls.folder/'expected.json')
    def setUp(self):
        self.data=wf.read(self.folder/'evidence/reopened.otio')
        self.tracks=self.data['tracks']['children']
    def check_reject(self):
        with self.assertRaises(ValueError):verify.inspect(self.data,self.expected,self.folder,'reopened')
    def test_wrong_topic_same_name(self):
        ref=self.tracks[0]['children'][0]['media_references']['DEFAULT_MEDIA']
        ref['target_url']=ref['target_url'].replace('Resilient','Intermittent')
        self.check_reject()
    def test_audio_swapped(self):
        self.tracks[1],self.tracks[2]=self.tracks[2],self.tracks[1];self.check_reject()
    def test_trim(self):
        self.tracks[0]['children'][1]['source_range']['duration']['value']-=1;self.check_reject()
    def test_track_removed(self):
        self.tracks.pop();self.check_reject()
    def test_disabled(self):
        self.tracks[0]['children'][0]['enabled']=False;self.check_reject()
    def test_still_missing(self):
        self.data=wf.read(self.folder/'evidence/offline.otio');self.check_reject()
    def test_no_disconnect(self):
        with self.assertRaises(ValueError):verify.inspect(self.data,self.expected,self.folder,'offline')
    def test_real_exports(self):
        for name in ('Resilient','Intermittent'):
            f=bridge.ROOT/name
            for phase in verify.PHASES:
                self.assertEqual(len(verify.inspect(wf.read(f/'evidence'/(phase+'.otio')),wf.read(f/'expected.json'),f,phase)),7)
    def test_bad_path(self):
        with self.assertRaises(ValueError):bridge.stage('../example',self.folder,self.folder)
class AgentTests(unittest.TestCase):
    def setUp(self):
        self.a,self.b=wf.read(wf.HOME/'agent-examples.json')
    def test_layout(self):
        self.assertEqual(ag.choose(self.a),'veil');self.assertEqual(ag.choose(self.b),'beat')
    def test_new_topic(self):
        p=ag.plan({'word':'Distant','lines':[['A star is far away.','星星离我们很远。','far away'],['It is distant.','它很遥远。','distant']]})
        self.assertEqual(ag.choose({'word':'Distant','lines':[]}), 'focus')
        self.assertEqual((len(p['nodes']),p['externalCalls'],p['estimatedFen']),(19,0,0))
    def test_budget(self):
        with self.assertRaises(ValueError):ag.plan(dict(self.a,budgetFen=50))
    def test_no_platform(self):
        with self.assertRaises(ValueError):ag.plan(dict(self.b,target='external'))
    def test_forbidden_name(self):
        for k in ('../path','C:','NUL','con',''):
            with self.assertRaises(ValueError):ag.plan(dict(self.a,word=k))
    def test_unsafe_ass(self):
        self.a['lines'][0][1]='{unsafe}'
        with self.assertRaises(ValueError):ag.plan(self.a)
    def test_oversize(self):
        self.a['lines'][1][2]='a'*31
        with self.assertRaises(ValueError):ag.plan(self.a)
    def test_minimum(self):
        with self.assertRaises(ValueError):ag.plan(dict(self.b,lines=self.b['lines'][:1]))
    def test_english(self):
        self.assertTrue(ag.speech.phonemes('A different sentence.'))
        with self.assertRaises(ValueError):ag.speech.phonemes('不支持中文口播。')
if __name__=='__main__':unittest.main(verbosity=2)
