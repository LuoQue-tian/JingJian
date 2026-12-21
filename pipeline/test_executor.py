"""F2 unit checks use only temporary folders and read-only F1 fixtures."""
import copy,tempfile,unittest,contextlib,io
from pathlib import Path
from unittest.mock import patch
from . import executor as ex,voiceflow as wf,planner as pl,film_audio

class Execution(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.store=pl.Plans(ex.FIXTURES)
        self.plan=self.store.read(ex.ORIGINAL['Resilient'])
        self.node=self.plan['nodes'][0]
    def test_complete_tools(self):
        self.assertEqual({k:v[0] for k,v in pl.TOOLS.items()},ex.NAMES)
        for name,key in ex.ORIGINAL.items():
            p=self.store.reopen(key)
            self.assertTrue(ex.preflight(p))
            self.assertEqual({s['id'] for s in p['brief']['shots']},set(film_audio.IPA[name]))
    def test_recall_hides_then_reveals_all_glyphs(self):
        from PIL import Image
        from .film_art import Scene
        for word in ('resilient','intermittent'):
            scene=Scene.__new__(Scene)
            scene.k=3
            scene.warm=word=='resilient'
            with patch('PIL.ImageDraw.ImageDraw.text') as draw:
                image=Image.new('RGB',(720,1280))
                scene.type(image,word,500,.1,0,delay=.25)
                self.assertEqual(draw.call_count,0)
                scene.type(image,word,500,.99,0,delay=.25)
                self.assertEqual(''.join(call.args[1] for call in draw.call_args_list),word)
    def test_cost_or_remote(self):
        for patching in [dict(externalCalls=1),dict(estimatedFen=1),dict(priceSource='unknown'),dict(ready=False)]:
            with self.assertRaises(ValueError):ex.preflight(dict(self.plan,**patching))
    def test_handoff_scope(self):
        for k in ('target','scope','topic'):
            b=dict(self.plan['brief'],**{k:'other'})
            with self.assertRaises(ValueError):ex.preflight(dict(self.plan,brief=b))
    def test_reject_unimplemented(self):
        for k in ('en','direction','seconds','asset','fx'):
            p=copy.deepcopy(self.plan)
            p['brief']['shots'][0][k]='unexpected'
            with self.assertRaises(ValueError):ex.preflight(p)
    def test_unknown_tool(self):
        self.node['tool']='arbitrary'
        with self.assertRaises(ValueError):ex.preflight(self.plan)
    def test_reject_lock_change(self):
        self.plan['lock'].pop('part.wing@1')
        with self.assertRaises(ValueError):ex.preflight(self.plan)
    def test_zero_output(self):
        for fn in (lambda d:None, lambda d:(d/'empty').touch()):
            with self.assertRaises(ValueError):ex.materialize(self.root,'abc',self.node,'v',fn)
        self.assertFalse(list(self.root.rglob('receipt.json')))
    def test_partial_write(self):
        def fail(d):
            (d/'file').write_bytes(b'part')
            raise RuntimeError('stop')
        with self.assertRaises(RuntimeError):ex.materialize(self.root,'abc',self.node,'v',fail)
        self.assertFalse(list(self.root.rglob('file')))
    def test_hit_and_repair(self):
        def build(d):(d/'file').write_bytes(b'data')
        def run():return ex.materialize(self.root,'abc',self.node,'v',build)
        first,status=run()
        self.assertEqual(status,'built')
        self.assertEqual(run(),(first,'hit'))
        (first/'file').write_bytes(b'changed')
        fixed,status=run()
        self.assertEqual(status,'repaired')
        self.assertNotEqual(first,fixed)
        self.assertTrue(ex.verified(fixed,'abc'))
        self.assertFalse(ex.verified(first,'abc'))
        (fixed/'file').unlink()
        self.assertEqual(run()[1],'repaired')
    def test_execution_fault(self):
        key=self.plan['id']
        def fail(tmp,node,*args):
            if node['kind']=='score':raise ValueError('test stop')
            wf.atomic(tmp/'test.json',node)
        with patch.object(ex.film_tools,'build',fail),contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError,'test stop'):ex.run(self.store,key,self.root)
            job=self.root/'runs'/key
            result=wf.read(job/'state.json')
            self.assertEqual((result['status'],result['current']),('failed','score'))
            self.assertTrue(result['recovery'])
            self.assertFalse((job/'ready.json').exists())
            retry=ex.run(self.store,key,self.root,1)
            self.assertEqual(retry['nodes'][0]['status'],'hit')
    def test_stale_snapshot(self):
        p=copy.deepcopy(self.plan)
        p['nodes'][2]['output']='tampered'
        wf.atomic(self.root/(p['id']+'.json'),p)
        with self.assertRaises(ValueError):ex.run(pl.Plans(self.root),p['id'],self.root)
        self.assertFalse((self.root/'runs').exists())
    def test_activation_requires_complete_package(self):
        with self.assertRaises(ValueError):ex.activate(self.root,'../x')
        with self.assertRaises(FileNotFoundError):ex.activate(self.root,self.plan['id'])
        self.assertFalse((self.root/'Resilient.json').exists())

if __name__=='__main__':unittest.main()
