from copy import deepcopy
import unittest
import numpy as np
from . import storyboard as sb, continuity as ct, flight, planner


class ContinuityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.draft = sb.propose('用飞蛾讲 Flutter',sb.AUDIENCES[0])
        cls.plan = sb.review(cls.draft)[2]

    def test_assets_and_signature(self):
        self.assertEqual(self.plan['id'],sb.wf.key({k:v for k,v in self.plan.items() if k!='id'}))
        self.assertEqual(self.plan['nodes'],planner.order(self.plan['nodes']))
        for k,v in ct.PINNED.items():
            self.assertEqual(self.plan['lock'][k],v)
        plan = deepcopy(self.plan)
        board = next(n for n in plan['nodes'] if n['id']=='board/s02')
        board['input']['versions']['part.wing@1']='invalid'
        with self.assertRaisesRegex(ValueError,'s02'):
            ct.bind(plan,self.draft['cast'])

    def test_unrecorded_changes_and_mixed_refs(self):
        for edit in [dict(actor=''),dict(actor='character.moth@2'),dict(look='jade@1'),
                     dict(style='meadow@2'),dict(pose='off'),dict(pose='cover',note=' '),
                     dict(look='unknown'),dict(pose='off',look='jade@1',note='离场'),
                     dict(file='external'),dict(note='sk-'+'a'*19)]:
            d = deepcopy(self.draft)
            d['cast'][1].update(edit)
            with self.assertRaises(ValueError):
                sb.review(d)

    def test_no_implicit_cast(self):
        d=deepcopy(self.draft)
        d['cast'].pop()
        with self.assertRaises(ValueError):
            sb.review(d)
        del d['cast']
        with self.assertRaises(ValueError):
            sb.review(d)
        d['style']='focus'
        self.assertNotIn('cast',sb.review(d)[2]['brief']['shots'][0])

    def test_style_only(self):
        d = deepcopy(self.draft)
        before = sb.review(d)[-1]
        d['cast'][1].update(look='jade@1',note='回忆镜头')
        _,_,plan,after = sb.review(d)
        self.assertEqual({k for k in before if before[k]!=after[k]},{'风格'})
        self.assertEqual(set(planner.change(self.plan,plan)['affected']),
                         {'board/s02','motion/s02','assembly','review','handoff'})
        with self.assertRaises(ValueError):
            sb.produce(None,d,before)

    def test_guide_and_wardrobe(self):
        d = sb.propose('Greet',sb.AUDIENCES[0])
        self.assertEqual([r['pose'] for r in d['cast']],['rest','nod','wave'])
        p = sb.review(d)[2]
        self.assertEqual(p['lock']['character.guide@1'],ct.GUIDE['character.guide@1'])
        for patch in [dict(actor=flight.ACTOR,pose='hover'),dict(look='jade@1'),
                      dict(pose='glide'),dict(pose='cover'),dict(pose='off')]:
            broken = deepcopy(d)
            broken['cast'][1].update(patch)
            with self.assertRaisesRegex(ValueError,'s02'):
                sb.review(broken)
        d['cast'][2].update(look='jade@1',note='绿外套示范')
        other = sb.review(d)[2]
        self.assertEqual(set(planner.change(p,other)['affected']),
                         {'board/s03','motion/s03','assembly','review','handoff'})

    def test_decode_mismatch(self):
        s = self.plan['brief']['shots'][1]
        path = sb.ag.ex.shelf.resolve(self.plan['lock'])[flight.ACTOR]
        scene = flight.Flight('Flutter',s,path,3)
        at = scene.n//2
        def rgb(frame):
            return np.asarray(frame)[:600]
        expected = rgb(scene.frame(at))
        clean = rgb(scene.frame(at,omit=True))
        ct.measure(expected,expected,clean,s)
        def alternate(**opts):
            other = dict(s,cast=dict(s['cast'],**opts))
            return rgb(flight.Flight('Flutter',other,path,3).frame(at))
        for altered in [clean,alternate(look='jade@1'),alternate(pose='rise'),255-expected]:
            with self.assertRaisesRegex(ValueError,'s02'):
                ct.measure(altered,expected,clean,s)
        absent = dict(s,cast=dict(s['cast'],pose='off',note='空镜'))
        with self.assertRaisesRegex(ValueError,'s02'):
            ct.measure(expected,clean,clean,absent)
        ct.measure(clean,clean,clean,absent)
