import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from . import studio_session as studio, review_ops, storyboard, voiceflow as wf
from .cut_project import Project


class Batch(unittest.TestCase):
    def setUp(self):
        self.p = Project(edit=True,export=True)
        self.p.sources = [dict(sha='x',frames=300,path=str(studio.DEMO))]
        self.p.rows = [dict(source=0,a=0,b=120),dict(source=0,a=180,b=300)]
        self.stats = dict(frames=100,brightness=[100]*3,edge=1,change=4)
        self.patch = patch.object(review_ops,'sample',return_value=self.stats)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def note(self,frame,end=None):
        return studio.anchor(self.p,'v',frame,'固定近景',end)

    def test_batch_rejects_stale_and_conflict_before_planning(self):
        a = self.note(36)
        for n in [dict(a,base='stale'),dict(a,source='stale'),dict(a,offset=2),self.note(35,60)]:
            with self.assertRaises(ValueError):
                studio.batch(self.p,'v',[a,n])
        review_ops.sample.assert_not_called()
        self.assertIsNone(self.p.pending)
        self.assertFalse(self.p.history)

    def test_ranges_and_source_coordinates(self):
        a,b = self.note(120,180),self.note(180,240)
        self.assertEqual(a['sourceFrame'],180)
        self.assertEqual(self.note(119)['shot'],'s01')
        for args in [(120,241),(99,121),(-1,), (240,)]:
            self.assertRaises(ValueError,self.note,*args)
        with patch.object(review_ops.llm,'saved_key',side_effect=AssertionError):
            rows,_ = studio.batch(self.p,'v',[b,a])
        self.assertEqual([(r['a'],r['b']) for r in rows],[(0,120),(180,240),(240,300)])
        self.assertIsNone(self.p.pending)

    def test_interior_push_returns_without_moving_source_edges(self):
        # Second clip begins at source frame 180 and timeline frame 120.
        note = studio.anchor(self.p,'v',130,'慢慢推近',230)
        rows,details = studio.batch(self.p,'v',[note])
        self.assertEqual([(r['a'],r['b']) for r in rows],
                         [(0,120),(180,190),(190,250),(250,290),(290,300)])
        self.assertEqual([r['review']['motion'] for r in rows[2:4]],['push','pull'])
        self.assertEqual(rows[2]['review']['zoom'],rows[3]['review']['zoom'])
        self.assertIn('6.33 秒起缓拉',details[0])
        self.assertEqual(len(self.p.rows),2)

    def test_cut_adjacent_note_or_shot_end_keeps_push(self):
        push = studio.anchor(self.p,'v',0,'慢慢推近',90)
        cases = [([push,self.note(90,120)],{}),([push],{'0':dict(cuts=[0,90,300])}),
                 ([studio.anchor(self.p,'v',0,'慢慢推近',120)],{}),
                 ([studio.anchor(self.p,'v',0,'慢慢推近')],{})]
        for notes,index in cases:
            self.p.indices = index
            rows,_ = studio.batch(self.p,'v',notes)
            self.assertEqual(rows[0]['review']['motion'],'push')
            self.assertEqual(rows[0]['b'],notes[0]['end'])

    def test_short_range_guard(self):
        for length in (71,72,80):
            note = studio.anchor(self.p,'v',0,'慢慢推近',length)
            rows,details = studio.batch(self.p,'v',[note])
            if length<72:
                self.assertIn('可能回跳',details[0])
                self.assertEqual(rows[0]['b'],length)
            else:
                self.assertEqual(rows[1]['review']['motion'],'pull')
                self.assertTrue(all(r['b']-r['a']>=36 for r in rows[:2]))

    def test_mock_remote_and_bad_reply(self):
        with patch.object(review_ops.llm,'saved_key',return_value=''),patch.object(review_ops.llm,'request_json') as call:
            call.return_value = dict(motion='pull',zoom=106,reason='拉远')
            rows,_ = studio.batch(self.p,'v',[self.note(4)],True)
            self.assertEqual(rows[0]['review']['motion'],'pull')
            self.assertEqual(set(call.call_args.args[2]),{'prior','metrics','feedback'})
            call.return_value['command'] = 'overwrite'
            self.assertRaises(ValueError,studio.batch,self.p,'v',[self.note(4)],True)

    def test_one_request_for_two_notes(self):
        notes=[self.note(3),self.note(124)]
        moves=[dict(motion='focus',zoom=105,reason='固定近景') for _ in notes]
        with patch.object(review_ops.llm,'saved_key',return_value=''), \
             patch.object(review_ops.llm,'request_json',return_value=dict(moves=moves)) as call:
            rows,_=studio.batch(self.p,'v',notes,True)
            call.assert_called_once()
            self.assertEqual(len(rows),2)
            payload=call.call_args.args[2]['notes']
            self.assertEqual(len(payload),2)
            self.assertEqual(set(payload[0]),{'feedback','metrics','prior'})
            moves.pop()
            self.assertRaises(ValueError,studio.batch,self.p,'v',notes,True)
        self.assertIsNone(self.p.pending)

    def test_atomic_failure(self):
        with TemporaryDirectory() as td:
            folder = Path(td)
            (folder/'A.mp4').write_bytes(b'movie')
            with patch.object(studio.review_render,'render',return_value=dict(sha=wf.digest(folder/'A.mp4'))):
                s = studio.Session.start(folder,self.p,{},None,print)
            s.add(12,'固定近景')
            s.add(155,'慢慢推近')
            s.plan()
            before = s.stamp
            with patch.object(studio.review_render,'render',side_effect=ValueError):
                self.assertRaises(ValueError,s.confirm)
            self.assertEqual(before,wf.digest(folder/'session.json'))
            self.assertNotIn('B',s.data)
            self.assertFalse(self.p.history)
            s.plan()
            s.save(notes=[])
            self.assertRaises(ValueError,s.confirm)
            (folder/'A.mp4').write_bytes(b'changed')
            self.assertRaises(ValueError,s.select,'A')

    def test_changed_approval(self):
        d = studio.propose('讲 Greet')
        original = storyboard.review(d)
        for field in [dict(tone='bella'),dict(lengths=[5,4,4])]:
            changed = storyboard.review(dict(d,**field))
            self.assertNotEqual(original[3]['稿件'],changed[3]['稿件'])
            self.assertNotEqual(original[2]['id'],changed[2]['id'])
        self.assertRaises(ValueError,storyboard.review,dict(d,lengths=[1,4,4]))
