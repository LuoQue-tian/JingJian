"""Range contracts; real mux + PCM + frame equality live in measure_range.py."""
import unittest, tempfile, shutil
from pathlib import Path
from unittest.mock import patch
from .quick_edit import Draft, ag, wf, ranges

class Intervals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.run_id = wf.read(ag.ROOT/'demo.json')['run']
        for part in ('runs','deliveries'):
            shutil.copytree(ag.ROOT/part/cls.run_id, cls.root/part/cls.run_id)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.d = self.reopen()
        self.rev = self.d.rollback(self.d.version['revision'])
        fake = patch.object(ranges,'encode',return_value=b'validated')
        self.encoder = fake.start()
        self.addCleanup(fake.stop)

    def reopen(self):
        return Draft(self.root, self.run_id)

    def test_invalid_bounds_and_revision(self):
        for a,b in [(-1,1),(360,361),(0,0),(2,1),(0,181),(1.,2),(False,1),(0,True)]:
            with self.assertRaises(ValueError):
                self.d.interval(a,b,self.rev)
        with self.assertRaises(ValueError):
            self.d.interval(0,1,self.rev+1)
        self.encoder.assert_not_called()

    def test_half_open(self):
        self.d.interval(120,240,self.rev)
        self.assertEqual(self.encoder.call_args.args[2],[('02-s02.mp4',0,120)])
        self.d.interval(90,270,self.rev)
        self.assertEqual(self.encoder.call_args.args[2],
                         [('01-s01.mp4',90,120),('02-s02.mp4',0,120),('03-s03.mp4',0,30)])

    def test_single_slot_and_invalidated_handle(self):
        a = self.d.interval(0,1,self.rev)
        self.assertIs(a,self.d.interval(0,1,self.rev))
        b = self.d.interval(1,2,self.rev)
        self.assertEqual(self.encoder.call_count,2)
        with patch.object(ranges,'play') as player:
            with self.assertRaises(ValueError):
                self.d.play(a)
            self.d.play(b)
            player.assert_called_once()
        self.d.rollback(self.rev)
        self.assertIsNone(self.d._last)
        with self.assertRaises(ValueError):
            self.d.play(b)

    def test_edit_during_render_discards_output(self):
        other = self.reopen()
        def interrupt(*_):
            other.edit('s02','月亮消失了。',self.rev)
            return b'stale'
        self.encoder.side_effect = interrupt
        with self.assertRaises(ValueError):
            self.d.interval(90,150,self.rev)
        self.assertIsNone(self.d._last)

    def test_other_window_invalidates_cached_result(self):
        a = self.d.interval(110,130,self.rev)
        self.reopen().rollback(self.rev)
        with patch.object(ranges,'play') as player:
            with self.assertRaises(ValueError):
                self.d.play(a)
            with self.assertRaises(ValueError):
                self.d.interval(110,130,self.rev)
            player.assert_not_called()

    def test_media_change_including_hot_path(self):
        a = self.d.interval(90,150,self.rev)
        for name in ['01-s01.mp4','02-s02.mp4','mix.wav','timings.json','receipt.json']:
            path = self.d.package/name
            old = path.read_bytes()
            try:
                path.write_bytes(b'drift')
                with self.assertRaises(ValueError):
                    self.d.interval(90,150,self.rev)
                with self.assertRaises(ValueError):
                    self.d.play(a)
            finally:
                path.write_bytes(old)

    def test_only_intersecting_clips(self):
        with patch.object(wf,'digest',wraps=wf.digest) as digest:
            self.d.interval(120,121,self.rev)
            clips={call.args[0].name for call in digest.call_args_list if call.args[0].suffix=='.mp4'}
        self.assertEqual(clips,{'02-s02.mp4'})

    def test_plan_and_asset_locks(self):
        item = self.d.interval(0,90,self.rev)
        with patch.object(ranges,'play') as player, patch('pipeline.quick_edit.shelf.resolve',side_effect=ValueError):
            with self.assertRaises(ValueError):
                self.d.play(item)
            player.assert_not_called()
        src = self.root/'runs'/self.run_id/'plan.json'
        old = src.read_bytes()
        try:
            src.write_bytes(b'{}')
            with self.assertRaises(ValueError):
                self.d.interval(0,90,self.rev)
        finally:
            src.write_bytes(old)

    def test_ready_state_preserves_equivalent_rerun(self):
        a = self.d.interval(1,2,self.rev)
        src = self.root/'runs'/self.run_id/'state.json'
        original = src.read_bytes()
        try:
            state = wf.read(src)
            state['nodes'][-1]['status'] = 'built'
            wf.atomic(src, state)
            self.assertIs(a, self.d.interval(1,2,self.rev))
            state['status'] = 'failed'
            wf.atomic(src, state)
            with self.assertRaises(ValueError):
                self.d.interval(1,2,self.rev)
        finally:
            src.write_bytes(original)
