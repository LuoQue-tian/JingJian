from pathlib import Path
import threading, tempfile, unittest
from unittest.mock import patch
from . import jobs, voiceflow as wf

class TaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources={k:jobs.Source(k) for k in jobs.NAMES}
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        p=patch.object(jobs,'Source',side_effect=lambda n:self.sources[n])
        p.start();self.addCleanup(p.stop)
        self.q=jobs.Queue(self.root,renderer=self.render)
        self.src=self.sources['lantern']
        self.d=dict(project='lantern',base='original',source=self.src.hash,edits=[dict(key='music',value=-1.)])
    def render(self,src,cfg,cache,progress):
        progress('test',51)
        p=cache/'test'
        p.write_bytes(b'fake')
        return dict(files={k:dict(path='test',sha=wf.digest(p)) for k in ['mp4','zh','en']})
    def submit(self):
        return self.q.action('submit',dict(self.d,plan=self.q.action('plan',self.d)['id']))['id']
    def test_double_submit(self):
        keys=[]
        workers=[threading.Thread(target=lambda:keys.append(self.submit())) for _ in range(5)]
        for t in workers:t.start()
        for t in workers:t.join()
        self.assertEqual((len(keys),len(set(keys)),len(self.q.view()['tasks'])),(5,1,1))
    def test_stale(self):
        with self.assertRaises(ValueError):self.q.action('plan',dict(self.d,source='stale'))
        with self.assertRaises(ValueError):self.q.action('submit',dict(self.d,plan='wrong'))
    def test_bounds(self):
        for k,v in [('grade/veil',3),('zh/moon-1','{bad}'),('sfx',float('nan')),('music',7),('grade/nothing',1)]:
            with self.assertRaises(ValueError):self.src.merge({},[dict(key=k,value=v)])
    def test_conflicting(self):
        with self.assertRaises(ValueError):self.src.merge({},self.d['edits']+[dict(key='music',value=2)])
    def test_notes(self):
        row=dict(project='lantern',version=self.src.meta['version'],sha256=self.src.meta['sha256'],shot='moon',
                 frame=30,offset=30,visual=self.src.shots['moon']['key'],text='中文=看见飞蛾了吗？')
        to_doc=lambda **kw:dict(format='shot-notes-1',notes=[dict(row,**kw)])
        self.assertEqual(self.src.notes(to_doc())['edits'][0]['key'],'zh/moon-1')
        self.assertTrue(self.src.notes(to_doc(text='慢一点'))['manual'])
        for bad in [dict(sha256='bad'),dict(visual='old'),dict(offset=13),dict(frame=-1)]:
            with self.assertRaises(ValueError):self.src.notes(to_doc(**bad))
    def test_restart(self):
        k=self.submit()
        self.q.state['tasks'][k].update(status='running',percent=55,attempt=1)
        self.q.save()
        q=jobs.Queue(self.root,self.render)
        self.assertEqual(q.view()['tasks'][k]['recoveries'],1)
        q.run_one()
        self.assertEqual(q.view()['tasks'][k]['status'],'ready')
        self.assertEqual(q.view()['tasks'][k]['attempt'],2)
    def test_cancel_pending(self):
        k=self.submit()
        self.q.action('cancel',dict(self.d,id=k))
        self.assertFalse(self.q.run_one())
        self.q.action('retry',dict(self.d,id=k))
        self.q.run_one()
        self.assertEqual(self.q.view()['tasks'][k]['status'],'ready')
    def test_cancel_running(self):
        k=self.submit()
        def render(*args):
            self.q.action('cancel',dict(self.d,id=k))
            args[-1]('test',60)
        self.q.renderer=render
        self.q.run_one()
        self.assertEqual(self.q.view()['tasks'][k]['status'],'cancelled')
    def test_tamper(self):
        k=self.submit();self.q.run_one()
        (self.q.cache/'test').write_bytes(b'broken')
        with self.assertRaises(ValueError):self.q.action('switch',dict(self.d,id=k))
        self.assertEqual(self.q.view()['projects']['lantern']['active'],'original')
    def test_history(self):
        k=self.submit();self.q.run_one()
        self.q.action('switch',dict(self.d,id=k))
        with self.assertRaises(ValueError):self.submit()
        self.assertEqual(self.q.action('undo',dict(self.d,base=k))['active'],'original')
    def test_source_protection(self):
        with self.assertRaises(ValueError):jobs.inside(self.root,self.root/'..'/'outside')

