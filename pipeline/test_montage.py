import unittest
from . import montage as m
from .studio_session import rough
from .cut_project import Project


class CharacterMontage(unittest.TestCase):
    def setUp(self):
        self.plan = m.propose('坚持的人物混剪')
        self.src = dict(sha='a',frames=1500)

    def choose(self,lines,cuts=(0,1500)):
        self.idx = dict(sourceSha='a',cuts=cuts,cues=lines)
        return m.select(self.src,self.idx,self.plan)

    def test_templates_are_local_and_editable(self):
        farewell = m.propose('离别人物混剪')
        self.assertEqual(farewell['preset'],'送别')
        self.assertEqual(m.propose('武侠人物混剪')['preset'],'守桥')
        self.assertEqual(m.propose('海岛人物混剪')['preset'],'自拟')
        self.assertNotEqual(farewell['beats'][3],self.plan['beats'][3])
        self.plan['beats'][3].update(query='冲刺')
        self.assertEqual(self.choose([(100,125,'他在冲刺')])[0]['role'],'行动')

    def test_assign_shared_hit_to_the_only_viable_role(self):
        picks = self.choose([(0,30,'一圈 计时'),(50,90,'一圈')])
        self.assertEqual([p['hit'] for p in picks],[50,0])
        self.assertEqual(m.missing(self.plan,picks),['阻力','行动','余韵'])
        self.assertEqual(picks[0]['a'],picks[1]['b'])
        picks[1].update(keep=False)
        self.assertIn('选择',m.missing(self.plan,picks))

    def test_action_prefers_sustained_take(self):
        p, = self.choose([(30,75,'白线'),(300,440,'白线'),(600,760,'白线')],[0,700,1500])
        self.assertEqual((p['hit'],p['a'],p['b']),(300,276,500))

    def test_cut_and_cue_boundaries(self):
        p,q = self.choose([(90,120,'一圈'),(121,159,'白线'),(170,210,'无关')],[0,89,135,1500])
        self.assertEqual((p['a'],p['b'],q['a'],q['b']),(89,120,120,159))  # One free frame goes to the right cue.
        self.assertIn('切镜',m.advice(self.plan,dict(q,start=q['a'],end=q['b'])))

    def test_ambiguous_or_offscreen_subtitles(self):
        with self.assertRaisesRegex(ValueError,'完整'):
            self.choose([(5,20,'一圈'),(15,30,'白线'),(1440,1502,'明早')])
        with self.assertRaisesRegex(ValueError,'索引'):
            m.select(self.src,dict(sourceSha='changed'),self.plan)

    def test_protect_original_cue_and_reason(self):
        p, = self.choose([(30,70,'一圈')])
        project = Project(edit=True,export=True)
        project.sources = [self.src]
        project.indices = {'0':self.idx}
        p.update(keep=True,start=30,end=67)
        with self.assertRaisesRegex(ValueError,'完整字幕'):
            rough(project,[p],'坚持',outline=self.plan)
        with self.assertRaisesRegex(ValueError,'依据变化'):
            rough(project,[dict(p,role='选择')],'坚持',outline=self.plan)

    def test_review_times_after_trim_and_exclusion(self):
        picks = self.choose([(20,60,'明早'),(220,400,'白线'),(500,555,'计时'),(760,812,'一圈')])
        for p in picks:
            p.update(keep=p['role']!='选择',start=p['hit'],end=p['cueEnd'])
        view = list(m.review_rows(dict(outline=self.plan,picks=picks)))
        self.assertEqual([r['frame'] for r in view],[0,52,232])
        self.assertEqual([r['source'] for r in view],[760,220,20])
