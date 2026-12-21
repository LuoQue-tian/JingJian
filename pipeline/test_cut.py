import unittest, copy
from . import cut, voiceflow as wf
from .cut import compile_project as compile, Conflict

class Timeline(unittest.TestCase):
    def setUp(self):
        self.p=wf.read(wf.HOME/'lantern.json')
        self.t=compile(self.p)
    def test_real_bounds(self):
        t=compile(cut.resolve_spect())
        self.assertEqual((t['frames'],len(t['shots']),len(t['cues'])),(2250,18,26))
        for kind,clips in t['edits'].items():
            self.assertEqual(len(clips),16)
            for c in clips:
                self.assertEqual(sum(r['end']-r['start'] for r in c['coverage']),c['end']-c['start'])
        self.assertEqual(t['edits']['clean'][6]['start'],1009)
        self.assertEqual(t['edits']['fine'][6]['start'],1005)
        self.assertEqual(t['edits']['fine'][6]['source_start'],0)
        self.assertEqual(t['edits']['fine'][6]['source'],'Ribbon26.mp4')
    def test_cut_only(self):
        self.p['shots'][0]['scene']['title']='Blue'
        self.assertEqual(cut.diff(self.t,compile(self.p))['picture'],['moon'])
    def test_dissolve(self):
        self.p['shots'][1]['scene']['title']='Frost'
        d=cut.diff(self.t,compile(self.p))
        self.assertEqual(d['picture'],['veil','word'])
        self.assertFalse(d['speech'])
    def test_bad_handle(self):
        self.p['shots'][2]['dissolve']=130
        with self.assertRaisesRegex(Conflict,'transition_handles'):compile(self.p)
    def test_locked(self):
        self.p['locked_end']=993
        self.p['shots'][0]['frames']+=13
        with self.assertRaises(Conflict) as raised:compile(self.p)
        self.assertEqual(raised.exception.report['delta_frames'],13)
        self.p['shots'][1]['lock_start']=156
        with self.assertRaisesRegex(Conflict,'locked_start'):compile(self.p)
    def test_id(self):
        for k in ['moon','../a','']:
            self.p['shots'][2]['id']=k
            with self.assertRaises(Conflict):compile(self.p)
    def test_insert_relink(self):
        a=cut.locate(self.t,181)
        self.p['shots'].insert(1,dict(id='extra',frames=30,scene={'style':'nocturne','mode':'moon','title':'Insert'}))
        new=compile(self.p)
        self.assertEqual(cut.relink(self.t,new,a)['frame'],211)
        self.assertEqual(cut.diff(self.t,new)['picture'],['extra'])
        self.assertFalse(cut.diff(self.t,new)['speech'])
        self.assertEqual(new['events'][1]['sample']-self.t['events'][1]['sample'],48000)
    def test_delete(self):
        self.p['shots'].pop(1)
        with self.assertRaisesRegex(Conflict,'shot_removed'):cut.relink(self.t,compile(self.p),cut.locate(self.t,180))
    def test_stale(self):
        with self.assertRaisesRegex(Conflict,'stale_note'):
            cut.relink(self.t,self.t,dict(cut.locate(self.t,0),version='old'))
    def test_noninteger_rate_no_drift(self):
        self.p['fps']=[30000,1001]
        t=compile(self.p)
        self.assertEqual(t['samples'],round(993*48000*1001/30000))
        self.assertEqual(sum(s['stop']-s['sample'] for s in t['shots']),t['samples'])
    def test_translation(self):
        self.p['shots'][0]['cues'][0]['zh']='看见了吗？'
        diff=cut.diff(self.t,compile(self.p))
        self.assertEqual(diff['subtitles'],['moon-1'])
        self.assertEqual(diff['picture']+diff['speech'],[])
    def test_invalid_offsets(self):
        self.p['shots'][0]['events'][0]['offset']=-1
        with self.assertRaisesRegex(Conflict,'event_outside'):compile(self.p)
        self.p['shots'][0]['events']=[]
        self.p['shots'][0]['cues'][0]['offset']=156*1600
        with self.assertRaisesRegex(Conflict,'cue_outside'):compile(self.p)

