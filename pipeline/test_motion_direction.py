import re
import unittest
from . import motion_direction as m


class Direction(unittest.TestCase):
    def test_every_scene_expands(self):
        c = m.catalog()
        self.assertEqual(len(c['recipes']),14)
        self.assertEqual(len(set(x['id'] for x in c['styles'])),12)
        for r in c['recipes']:
            for style in r['styles']:
                plan = m.propose(r['scene'],style)
                self.assertEqual(list(plan['suggestions']),r['fx'])
                self.assertTrue(all(' · ' in x for x in plan['suggestions'].values()))
        self.assertEqual(m.propose('引文卡','INK')['style']['bpm'],70)

    def test_inventory_and_offline_guide(self):
        c = m.catalog()
        html = m.BOOK.with_name('motion.html').read_text(encoding='utf8')
        count = 0
        for group,size in zip('TEXCSDPFU',(13,10,12,10,10,10,9,9,7),strict=True):
            items = c['groups'][group]['effects']
            self.assertEqual(list(items),[f'{group}{i+1:02}' for i in range(size)])
            for code,entry in items.items():
                self.assertEqual(html.count(f'id="{code}"'),1)
                self.assertIn(entry.split(' · ')[1],html)
                count += 1
        self.assertEqual(count,90)
        self.assertEqual(len(re.findall('<option>',html)),27)

    def test_fractional_beats_and_offset(self):
        self.assertEqual(m.beat_frame(128,128),1800)
        self.assertEqual(m.beat_frame(1,120,30,8),23)
        self.assertEqual(m.timing(0,84,'字')['delta'],-6)
        self.assertEqual(m.timing(84,183,'字')['delta'],3)
        self.assertEqual(m.timing(84,183,'字',offset=3)['delta'],0)

    def test_reading_and_invalid_input(self):
        self.assertEqual(m.timing(0,17,'一二三四 五六七八')['shortBy'],13)
        self.assertEqual(m.timing(0,9,'字')['readFrames'],15)
        with self.assertRaises(ValueError):
            m.timing(0,4,'字',0)
        with self.assertRaises(ValueError):
            m.propose('未收录')
