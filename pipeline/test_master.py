"""Read-only tests. All mutations use temporary fixture copies."""
import unittest,tempfile,copy,shutil,wave
from pathlib import Path
from unittest.mock import patch
import numpy as np
from . import master_av as av,master_qc as q,roles as r,voiceflow as wf

class Masters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=r.source('Resilient')
        cls.folder=r.FINAL/'Resilient'
        cls.rows=q.timeline(cls.c['plan'])
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.temp=Path(d.name)
    def test_unpinned(self):
        with self.assertRaises(ValueError):q.unpack('unknown',self.temp)
        with patch.dict(q.TRUSTED,{'Resilient':'stale'}):
            with self.assertRaises(ValueError):q.unpack('Resilient',self.temp)
        self.assertFalse((self.temp/'Resilient').exists())
    def test_locked(self):
        c,d=q.unpack('Resilient',self.temp)
        self.assertEqual(q.fingerprints(c,d)['mismatch'],[])
        (d/'extra').write_bytes(b'extra')
        self.assertEqual(q.fingerprints(c,d)['extra'],['extra'])
        (d/'music.wav').write_bytes(b'bad')
        self.assertEqual(q.fingerprints(c,d)['mismatch'],['music.wav'])
    def test_csv(self):
        self.assertEqual(q.csv_check(self.folder,self.rows)[2]['startFrame'],330)
        p=self.temp/'timeline.csv'
        p.write_text((self.folder/p.name).read_text('utf-8-sig').replace('330','331'),'utf8')
        with self.assertRaises(ValueError):q.csv_check(self.temp,self.rows)
    def test_xml_project(self):
        self.assertEqual(q.xml_check(self.folder,self.rows)['audioLanes'],3)
        x=self.temp/'timeline.fcpxml'
        for original,change in [('1/30s','1/25s'),('24s','22s'),('r1','wrong'),('1080','720')]:
            x.write_text((self.folder/x.name).read_text('utf8').replace(original,change,1),'utf8')
            with self.assertRaises(ValueError):q.xml_check(self.temp,self.rows)
    def test_rel_paths(self):
        for name in [s['source'] for s in self.rows]+['music.wav','sfx.wav','voice.wav']:(self.temp/name).touch()
        x=self.temp/'timeline.fcpxml'
        for path in ['../01-hook.mp4','https://invalid.invalid/file','./03-roots.mp4','file:///C:/unexpected']:
            x.write_text((self.folder/x.name).read_text('utf8').replace('./01-hook.mp4',path),'utf8')
            with self.assertRaisesRegex(ValueError,'缺少或错连'):q.xml_check(self.temp,self.rows)
    def test_timecodes(self):
        self.assertEqual(av.millis('00:00:01,250'),1250)
        self.assertEqual(av.millis('0:00:01.25',True),1250)
        for v in ['00:63:00,000','00:00:00.000','-1:00:00,000','00:00:60,000']:
            with self.assertRaises(ValueError):av.millis(v)
    def test_text_and_overrun(self):
        f=self.temp/'English.srt'
        for a,b in [('storm','snow'),('00:00:00,300','00:00:01,500'),('00:00:03,625','00:00:06,625')]:
            f.write_text((self.folder/f.name).read_text('utf8').replace(a,b,1),'utf8')
            with self.assertRaises(ValueError):av.srt(f,self.c['timings'],'en')
    def test_ass(self):
        f=self.temp/'Bilingual.ass'
        ref=av.srt(self.folder/'English.srt',self.c['timings'],'en')
        for a,b in [('540','5'),('1532','1888'),('storm','snow'),('0:00:00.30','0:00:00.43')]:
            f.write_text((self.folder/f.name).read_text('utf8').replace(a,b,1),'utf8')
            with self.assertRaises(ValueError):av.ass_structure(f,self.c['timings'],ref)
    def test_track_length(self):
        with wave.open(str(self.temp/'a.wav'),'wb') as f:
            f.setparams((2,2,48000,0,'NONE','NONE'));f.writeframes(b'\x00'*400)
        with self.assertRaises(ValueError):av.pcm(self.temp/'a.wav',1)
    def test_signal_levels(self):
        x=np.zeros((16,2),'float32')
        for peak in [0,1,float('nan'),-1]:
            x[4,1]=peak
            with self.assertRaises(ValueError):av.stats(x,1)
        x[4,1]=-.5
        self.assertEqual(av.stats(x,1)['peakSample'],4)
    def test_voice_window(self):
        cue=[dict(id='s',start=100,stop=9000,until=10000)]
        x=np.zeros((10000,2));x[110:8950]=2000
        self.assertEqual(av.voice_windows(x,cue)[0]['lastSample'],8949)
        x[9200]=1000
        with self.assertRaises(ValueError):av.voice_windows(x,cue)
        with self.assertRaises(ValueError):av.voice_windows(np.zeros_like(x),cue)
    def test_runs(self):
        self.assertEqual(av.longest([0,1,0,1,1,0]),dict(first=3,count=2))
        self.assertEqual(av.longest([0,0]),dict(first=None,count=0))
    def test_rights_not_public(self):
        p=copy.deepcopy(self.c['plan'])
        evidence=q.rights(p)
        self.assertEqual(evidence['publicUse'],'blocked')
        self.assertTrue(all(a['scope']=='internal-preview' for a in evidence['assets']))
        self.assertTrue(evidence['missing'])
        p['brief']['target']='publish'
        with self.assertRaises(ValueError):q.rights(p)
    def test_stale_asset(self):
        p=copy.deepcopy(self.c['plan'])
        p['lock'].pop('part.wing@1')
        with self.assertRaises(ValueError):q.rights(p)
    def test_no_automatic_human_approval(self):
        for topic in r.PINS:
            report=wf.read(q.ROOT/topic/'report.json')
            self.assertFalse(report['publishable'])
            self.assertEqual(set(report['human'].values()),{'pending'})
            self.assertIn('colour-tags',report['warnings'])
            self.assertIn('edge-graphics',report['warnings'])
            self.assertEqual(len(report['failures']),0)
if __name__=='__main__':unittest.main()
