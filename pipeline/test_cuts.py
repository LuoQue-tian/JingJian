import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from . import cut_media as m
from .cut_project import Project,phrase


class Cuts(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        self.movie=self.folder/'我的片.mp4'
        shutil.copyfile(m.DEMO/'Dawn.mp4',self.movie)
        self.p=Project(edit=True,export=True)
        self.p.add([self.movie])

    def test_no_write_from_text(self):
        p=self.p
        result=p.call('suggest',version=p.version,text='把第一段开头剪掉2秒')
        self.assertEqual(p.rows[0]['a'],0)
        p.full(0)
        with self.assertRaises(ValueError):
            p.call('confirm',version=p.version,token=result['token'])
        for cmd in ('发布成片','打开终端','删掉后面几段','第1段开头剪掉10秒'):
            with self.assertRaises(ValueError):
                p.call('suggest',version=p.version,text=cmd)

    def test_denied(self):
        for op in ('confirm','export','rollback','edit'):
            with self.assertRaises(PermissionError):
                Project().call(op)

    def test_reopen_conflict(self):
        path=self.folder/'版本.jjcut'
        self.p.save(path)
        q=Project.open(path)
        self.p.full(0)
        self.p.save(path)
        with self.assertRaises(ValueError):q.save(path)
        self.movie.write_bytes(b'broken')
        with self.assertRaises(ValueError):m.verify(self.p.sources[0])

    def test_no_overwrite_or_oversized_preview(self):
        with self.assertRaises(ValueError):
            self.p.call('export',version=self.p.version,target=self.movie)
        with self.assertRaises(ValueError):
            self.p.call('preview',version=self.p.version,start=0,end=181)
        m.verify(self.p.sources[0])

    def test_subtitle_miss(self):
        with self.assertRaises(ValueError):
            m.recommend(self.p.sources[0],{'sourceSha':self.p.sources[0]['sha'],'cuts':[0,270],
                        'cues':[(0,10,'无关')]},'光线')

    def test_mixed_sources(self):
        muted=self.folder/'silent.mp4'
        other=self.folder/'portrait.mp4'
        m.run('ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=320x180:r=25:d=3',muted)
        m.run('ffmpeg','-v','error','-f','lavfi','-i','color=orange:s=180x320:r=24:d=3','-f','lavfi',
              '-i','sine=frequency=700:duration=3:sample_rate=44100',other)
        p=Project(edit=True,export=True)
        p.add([muted,other])
        p.call('edit',version=p.version,kind='trim',i=1,arg=(7,59))
        target=self.folder/'mixed.mp4'
        p.call('export',version=p.version,target=target)
        v,a,_=m.probe(target)
        self.assertEqual((int(v['nb_frames']),a['sample_rate']),(142,'48000'))
        pcm=m.run('ffmpeg','-v','error','-i',target,'-vn','-f','s16le','pipe:1').stdout
        self.assertFalse(any(pcm[:48000*4*2]))
        self.assertTrue(any(pcm[48000*4*3:]))
