from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from . import layers, native_review as native, cut_media as media, review_ops as ops
from .review_panel import DEMO_MANIFEST, DEMO_ROWS, DEMO_B
from .cut_project import Project


class Layers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=media.DEMO/'Guide'
        cls.p=layers.open_project(cls.folder)

    def test_artifact_binding(self):
        self.assertEqual(self.p.sources[0]['layers'],DEMO_MANIFEST)
        self.assertEqual(media.digest(self.folder/'Preview.mp4'),DEMO_B)
        self.assertRaises(ValueError,layers.load,self.folder,'wrong')

    def test_headroom_and_flat(self):
        p=self.p
        note=DEMO_ROWS[1]['review']['note']
        ans,msg,i=ops.plan(p,0,note,'向导')
        self.assertEqual(i,1)
        self.assertEqual(ans['rows'],DEMO_ROWS)
        self.assertEqual(ans['rows'][0],p.rows[0])
        self.assertEqual(ans['rows'][2],p.rows[2])
        self.assertIn('页眉留白',msg)
        other=Project(edit=True)
        other.add([self.folder/'monitor.mp4'])
        other.replace(p.rows)
        self.assertRaisesRegex(ValueError,'已合成',ops.plan,other,1,note,'向导')

    def test_save_and_rollback(self):
        p=layers.open_project(self.folder)
        p.replace(DEMO_ROWS)
        with TemporaryDirectory() as td:
            path=Path(td)/'留白.jjcut'
            p.save(path)
            q=Project.open(path)
            self.assertEqual(q.sources,p.sources)
            self.assertEqual(q.rows,p.rows)
            q.call('rollback',version=q.version)
            self.assertEqual(q.rows,self.p.rows)

    def test_refuse_mixed(self):
        with TemporaryDirectory() as td:
            flat=media.inspect(self.folder/'monitor.mp4')
            with self.assertRaisesRegex(ValueError,'独立交接'):
                native.prepare(td,[*self.p.sources,flat],[self.p.rows[0],dict(source=1,a=0,b=120)])
            self.assertEqual(list(Path(td).iterdir()),[])

    def test_manifest_traversal(self):
        with TemporaryDirectory() as td:
            meta=json.loads((self.folder/'layers.json').read_text('utf8'))
            meta['files']['../bogus']=meta['files'].pop('actor.mov')
            (Path(td)/'layers.json').write_text(json.dumps(meta),'utf8')
            self.assertRaisesRegex(ValueError,'轨道清单',layers.load,td)

    def test_track_mutation(self):
        def time(n):return dict(value=n,rate=30)
        def track(name):
            return dict(kind='Audio' if name in layers.AUDIO else 'Video',children=[
                dict(name=name,enabled=True,source_range=dict(start_time=time(c['a']),duration=time(120)))
                for c in DEMO_ROWS])
        tracks=[track(name) for name in layers.TRACKS]
        otio=dict(tracks=dict(children=tracks))
        layers.check_tracks(otio,DEMO_ROWS)
        tracks[1]['children'][1]['source_range']['start_time']['value']+=1
        self.assertRaises(ValueError,layers.check_tracks,otio,DEMO_ROWS)
        tracks[1]=track('title.mov')
        self.assertRaises(ValueError,layers.check_tracks,otio,DEMO_ROWS)
        tracks.pop()
        self.assertRaises(ValueError,layers.check_tracks,otio,DEMO_ROWS)
