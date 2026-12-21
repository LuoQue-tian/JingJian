import copy,tempfile,unittest
from unittest.mock import patch
from . import planner as p,voiceflow as wf

class Planner(unittest.TestCase):
    def setUp(self):
        self.b=p.examples()[0]
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s=p.Plans(tmp.name)
    def fail_code(self,b,code):
        r=p.compile_plan(b)
        self.assertFalse(r['ready'])
        self.assertEqual(r['nodes'],[])
        self.assertIn(code,[e['code'] for e in r['errors']])
    def test_stable(self):
        for b in p.examples():
            a=p.compile_plan(b)
            self.assertTrue(a['ready'])
            self.assertEqual(a,p.compile_plan(b))
            self.assertEqual(a['estimatedFen'],0)
            self.assertEqual(a['externalCalls'],0)
            self.assertEqual(len(a['nodes']),7+6*len(b['shots']))
            done=set()
            for n in a['nodes']:
                self.assertTrue(set(n['deps'])<=done)
                self.assertTrue(n['recovery'] and n['output'] and n['input'])
                done.add(n['id'])
    def test_no_writes(self):
        with patch.object(wf,'atomic',side_effect=AssertionError('write')):
            self.assertTrue(p.compile_plan(self.b)['ready'])
    def test_one_shot(self):
        a=p.compile_plan(self.b)
        self.b['shots'][1]['direction']+=' 小幅上移'
        d=p.change(a,p.compile_plan(self.b))
        self.assertEqual(d['affected'],['board/reveal','motion/reveal','assembly','review','handoff'])
        self.assertEqual(len(d['same']),26)
    def test_caption_only(self):
        a=p.compile_plan(self.b)
        self.b['shots'][0]['zh']='风暴中的树枝。'
        self.assertEqual(p.change(a,p.compile_plan(self.b))['affected'],
            ['caption/hook','subtitles','assembly','review','handoff'])
    def test_fx_only(self):
        a=p.compile_plan(self.b)
        self.b['shots'][0]['fx']='sfx.glass@1'
        self.assertEqual(p.change(a,p.compile_plan(self.b))['affected'],
            ['fx/hook','mix','assembly','review','handoff'])
    def test_missing(self):
        for field in self.b:
            b=self.b.copy()
            del b[field]
            self.assertFalse(p.compile_plan(b)['ready'])
    def test_duration(self):
        self.fail_code(dict(self.b,duration=23),'timing')
        self.b['shots'][0]['seconds']=True
        self.fail_code(self.b,'input')
    def test_shot_ids(self):
        for k in ['hook','../a','',None]:
            self.b['shots'][1]['id']=k
            self.fail_code(self.b,'input')
    def test_bad_assets(self):
        for item in ['prop.moon@2','../x','sfx.chime@1','voice.kokoro@1']:
            self.b['shots'][0]['asset']=item
            self.fail_code(self.b,'asset')
    def test_dependency(self):
        a=p.compile_plan(self.b)
        dep='part.wing@1'
        n=next(n for n in a['nodes'] if n['id']=='board/recall')
        self.assertEqual(n['input']['versions'][dep],a['lock'][dep])
        a['lock'][dep]='00'
        self.assertEqual(p.compile_plan(self.b,a['lock'])['errors'][0]['code'],'version')
    def test_corrupt(self):
        with patch.object(p.shelf,'resolve',side_effect=ValueError('hash')):
            self.fail_code(self.b,'asset')
    def test_permissions(self):
        self.fail_code(dict(self.b,target='publish'),'permission')
        self.fail_code(dict(self.b,scope='public'),'permission')
        self.fail_code(dict(self.b,tool='online'),'input')
        self.fail_code(dict(self.b,voice='web'),'profile')
    def test_unknown_cost(self):
        with patch.dict(p.RATES,{'ffmpeg.mux':None}):self.fail_code(self.b,'unknown-price')
    def test_budget(self):
        for v in [-1,0.5,True,None]:self.fail_code(dict(self.b,budgetFen=v),'budget')
        with patch.dict(p.RATES,{'ffmpeg.mux':10}):
            self.fail_code(dict(self.b,budgetFen=9),'budget')
            self.assertTrue(p.compile_plan(dict(self.b,budgetFen=10))['ready'])
    def test_graph_invalid(self):
        a=p.compile_plan(self.b)['nodes']
        for invalid in [[*a,a[0]],[dict(a[0],deps=['handoff']),*a[1:]],[dict(a[0],deps=['missing']),*a[1:]]]:
            with self.assertRaises(ValueError):p.order(invalid)
    def test_model_missing(self):
        with patch.object(wf,'engine',side_effect=FileNotFoundError()):self.fail_code(self.b,'engine')
    def test_stale_save(self):
        key=p.compile_plan(self.b)['id']
        with self.assertRaises(ValueError):self.s.save(dict(self.b,topic='other'),key)
        self.assertEqual(self.s.list(),[])
    def test_immutable(self):
        a=p.compile_plan(self.b)
        key=a['id']
        self.s.save(self.b,key)
        self.assertEqual(self.s.save(self.b,key),a)
        self.assertEqual(self.s.list(),[key])
        self.assertEqual(p.Plans(self.s.root).reopen(key),a)
        a['nodes'][0]['tool']='changed'
        wf.atomic(self.s.root/(key+'.json'),a)
        with self.assertRaises(ValueError):self.s.reopen(key)
        with self.assertRaises(ValueError):self.s.read('../queue')
    def test_recheck_model(self):
        key=p.compile_plan(self.b)['id']
        self.s.save(self.b,key)
        with patch.object(wf,'engine',return_value={'changed':1}):
            with self.assertRaises(ValueError):self.s.reopen(key)
if __name__=='__main__':unittest.main()
