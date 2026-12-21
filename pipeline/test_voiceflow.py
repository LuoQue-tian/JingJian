import json,unittest,tempfile,wave,hashlib
from pathlib import Path
from unittest.mock import patch
from . import voiceflow as wf

def fake(req,out):
    with wave.open(str(out),'wb') as w:
        w.setparams((1,2,48000,100,'NONE','NONE'))
        w.writeframes(hashlib.sha256(req['text'].encode()).digest()[:2]*100)
    return dict(cost=0,duration_samples=100,sha256=wf.digest(out))

class Flow(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.story=[[0,'A','','',1],[1,'B','','',1],[2,'A','','',1]]
        self.plan=wf.make_plan(self.story,'sapi',3)
        self.mock=patch.object(wf.speech,'synthesize',side_effect=fake)
        self.synth=self.mock.start()
        self.addCleanup(self.mock.stop)
    def run_job(self,plan=None,**kw):
        return wf.execute(plan or self.plan,self.root,**kw)
    def test_duplicate_and_rerun(self):
        self.assertEqual(self.run_job()['calls'],2)
        self.assertEqual(self.run_job(max_new=0)['calls'],0)
    def test_interrupted(self):
        def crash(r,o):
            if r['text']=='B': raise OSError('offline')
            return fake(r,o)
        self.synth.side_effect=crash
        with self.assertRaises(OSError):self.run_job()
        self.synth.side_effect=fake
        self.assertEqual(self.run_job()['calls'],1)
    def test_changed(self):
        self.run_job()
        self.story[1][1]='B2'
        self.assertEqual(self.run_job(wf.make_plan(self.story,'sapi',3))['calls'],1)
    def test_damaged(self):
        first=self.run_job()
        next((self.root/'cache').glob('*.wav')).write_bytes(b'broken')
        again=self.run_job()
        self.assertEqual(again['calls'],1)
        self.assertEqual(again['sha256'],first['sha256'])
    def test_preflight(self):
        with self.assertRaises(ValueError):self.run_job(max_new=1)
        with self.assertRaises(ValueError):self.run_job(dict(self.plan,cost=2))
        self.synth.assert_not_called()
    def test_conflict(self):
        self.story[1][0]=.001
        r=self.run_job(wf.make_plan(self.story,'sapi',3))
        self.assertEqual(r['status'],'retime')
        self.assertFalse((self.root/'jobs'/r['job']/'voice.wav').exists())
    def test_change_only_time(self):
        self.run_job()
        self.story[1][0]=1.4
        self.assertEqual(self.run_job(wf.make_plan(self.story,'sapi',3))['calls'],0)
    def test_writer_lock(self):
        with wf.exclusive(self.root):
            with self.assertRaises(RuntimeError):self.run_job()
if __name__=='__main__':unittest.main()
