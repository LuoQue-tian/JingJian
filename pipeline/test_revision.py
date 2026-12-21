import copy, unittest, tempfile
from unittest.mock import patch
from pathlib import Path
from . import revision as rev, voiceflow as wf

class Changes(unittest.TestCase):
    def setUp(self):
        self.story=[[0.1,'A','甲','a',1],[3,'B','乙','b',1]]
        self.lines=[[1,100,1650,'甲'],[2,2940,4400,'乙']]
        self.r=dict(story=wf.key(self.story),provider='kokoro',grades={},music_db=0.,sfx_db=0.,
            nodes={'delivery':dict(outputs={'Spect.mp4':'a'*64}),'shot-0':{},'shot-100':{}})
        self.note=dict(frame=110,line=2,shotStart=100,text='中文=第二句')
        self.doc=dict(sha256='a'*64,fps=30,notes=[self.note])
    def plan(self):
        return rev.make_plan(self.r,self.story,self.lines,self.doc)
    def test_subtitle(self):
        plan=self.plan()
        self.assertEqual('第二句',plan['config']['story'][1][2])
        self.assertEqual('乙',self.story[1][2])
        self.assertEqual(['captions','delivery','picture'],plan['affected'])
    def test_stale(self):
        for doc in [dict(fps=24),dict(sha256='b'*64),dict(notes=[])]:
            with self.assertRaises(ValueError):
                rev.make_plan(self.r,self.story,self.lines,{**self.doc,**doc})
    def test_alignment(self):
        for bad in [dict(frame=2250),dict(frame=True),dict(line=1),dict(shotStart=0),dict(frame=70,line=1,shotStart=0)]:
            with self.assertRaises(ValueError):
                rev.make_plan(self.r,self.story,self.lines,dict(self.doc,notes=[dict(self.note,**bad)]))
    def test_manual(self):
        self.note['text']='这个镜头太生硬'
        self.assertEqual(self.plan()['manual'],[self.note])
        self.assertEqual(self.plan()['changes'],{})
    def test_duplicate(self):
        self.doc['notes'].append(self.note.copy())
        self.assertEqual(len(self.plan()['changes']),1)
        self.doc['notes'][1]['text']='中文=冲突'
        with self.assertRaises(ValueError):self.plan()
    def test_ranges(self):
        for val in ['饱和度=2.01','配乐=nan','音效=50 dB','中文={bad}','饱和度=1dB','音效=-25']:
            self.note['text']=val
            with self.assertRaises(ValueError):self.plan()
    def test_mix(self):
        self.note['text']='配乐：-1.5 dB'
        self.assertEqual(self.plan()['affected'],['delivery','mix'])
        self.assertEqual(self.plan()['config']['music_db'],-1.5)
    def test_shot(self):
        self.note['text']='饱和度=0.6'
        self.assertEqual(self.plan()['config']['grades'],{'100':.6})
    def test_snapshot_boundaries_and_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with patch.multiple(rev,ROOT=root,VERS=root/'versions',INDEX=root/'latest.json'):
                folder=root/'delivery'
                folder.mkdir()
                p=folder/'Spect.mp4'
                p.write_bytes(b'video')
                self.r['nodes']={'delivery':dict(path='delivery',outputs={'Spect.mp4':wf.digest(p)})}
                key=rev.snapshot(self.r,self.story)
                self.assertEqual(rev.load_version(key)[1],self.story)
                with self.assertRaises(ValueError):rev.load_version('../latest')
                p.write_bytes(b'bad')
                with self.assertRaises(ValueError):rev.load_version(key)
    def test_rollback_if_publish_fails(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with patch.multiple(rev,ROOT=root,VERS=root,INDEX=root/'latest.json'), \
                    patch.object(rev,'current',return_value=(self.r,'old',self.story)), \
                    patch.object(rev,'load_version',return_value=(self.r|{'id':'new'},self.story)), \
                    patch.object(rev.review,'publish',side_effect=RuntimeError()):
                with self.assertRaises(RuntimeError):rev.switch('new')
                self.assertEqual(wf.read(rev.INDEX),self.r)

