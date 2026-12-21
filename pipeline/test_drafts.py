import unittest, tempfile, copy
from unittest.mock import patch
from . import drafts, jobs, voiceflow as wf

class Drafts(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.q=drafts.Queue(tmp.name)
        self.name='quiz'
        self.create=dict(project=self.name,base='original',title='试剪')
        self.row=self.q.action('create',self.create)
        self.ref=dict(project=self.name,rev=1,draft=self.row['id'])
        self.moth='character.moth@1'
        self.fx='sfx.wing@1'
    def save(self,slots=None,edits=None,ref=None):
        c=drafts.catalog()
        slots=slots or {}
        data=dict(ref or self.ref,edits=edits or {},slots=slots,versions={v:c.get(v,{}).get('version') for v in slots.values()})
        return self.q.action('save',data)
    def test_projects_are_separate(self):
        other=self.q.action('create',dict(self.create,project='lantern'))
        with self.assertRaises(ValueError):self.save(ref=dict(self.ref,project='lantern'))
        self.assertEqual(self.q.view()['drafts'][other['id']]['edits'],{})
    def test_conflict(self):
        self.save(edits={'music':1})
        with self.assertRaises(ValueError):self.save(edits={'music':2})
        self.assertEqual(self.q.view()['drafts'][self.row['id']]['edits'],{'music':1})
    def test_unfinished_text_saved_but_not_rendered(self):
        self.save(edits={'zh/pair-1':''})
        q=drafts.Queue(self.q.root)
        with self.assertRaises(ValueError):q.action('plan',dict(self.ref,rev=2))
        self.assertEqual(q.view()['drafts'][self.row['id']]['edits']['zh/pair-1'],'')
    def test_slot_constraints(self):
        for slot,v in [('visual/pair',self.fx),('fx/pair',self.moth),('visual/word',self.moth),
                       ('fx/pair','voice.kokoro@1'),('visual/pair','../unknown'),('music/pair',self.moth)]:
            with self.subTest(slot=slot,v=v),self.assertRaises(ValueError):self.save({slot:v})
    def test_stale_catalog(self):
        with self.assertRaises(ValueError):
            self.q.action('save',dict(self.ref,edits={},slots={'fx/pair':self.fx},versions={self.fx:'bad'}))
    def test_lock_tampering(self):
        self.save({'visual/pair':self.moth})
        self.q.state['drafts'][self.row['id']]['lock'].pop('part.wing@1')
        with self.assertRaises(ValueError):self.q.action('plan',dict(self.ref,rev=2))
    def test_worker_rechecks(self):
        self.save({'visual/pair':self.moth})
        d=dict(self.ref,rev=2)
        key=self.q.action('plan',d)['id']
        self.q.action('submit',dict(d,plan=key))
        with patch.object(drafts.shelf,'resolve',side_effect=ValueError('drift')):
            self.q.run_one()
        self.assertEqual(self.q.task(key,self.name)['status'],'failed')
        self.assertEqual(self.q.view()['projects'][self.name]['active'],'original')
    def test_preview_stale_and_task_snapshot(self):
        self.save({'visual/pair':self.moth})
        d=dict(self.ref,rev=2)
        key=self.q.action('plan',d)['id']
        self.q.action('submit',dict(d,plan=key))
        self.save({'fx/pair':self.fx},ref=d)
        with self.assertRaises(ValueError):self.q.action('submit',dict(d,rev=3,plan=key))
        with self.assertRaises(ValueError):self.q.action('submit',dict(d,plan=key))
        self.assertEqual(self.q.task(key,self.name)['config']['_slots'],{'visual/pair':self.moth})
    def test_branch_inherit_and_clear(self):
        self.save({'visual/pair':self.moth},edits={'music':2})
        d=dict(self.ref,rev=2)
        key=self.q.action('plan',d)['id']
        self.q.action('submit',dict(d,plan=key))
        self.q.task(key,self.name)['status']='ready'
        self.q.state['projects'][self.name]['active']=key
        new=self.q.action('create',dict(self.create,base=key))
        self.assertIn('part.wing@1',new['lock'])
        self.assertEqual(self.q.action('plan',d)['id'],key)
        ref=dict(self.ref,draft=new['id'])
        self.save(ref=ref)
        p=self.q.action('plan',dict(ref,rev=2))
        self.assertEqual(p['config'],{'music':2.})
        self.assertEqual(p['changes']['visual/pair'],[self.moth,None])
    def test_save_disk_error(self):
        with patch.object(self.q,'save',side_effect=OSError('full')),self.assertRaises(OSError):
            self.save(edits={'music':3})
        self.assertEqual(self.q.view()['drafts'][self.row['id']],self.row)
    def test_thumbnails(self):
        for k,r in drafts.catalog().items():
            typ,data=drafts.thumbnail(k)
            self.assertTrue(data.startswith(b'RIFF' if r['slot']=='fx' else b'\x89PNG'))
        with self.assertRaises(ValueError):drafts.thumbnail('../catalog.json')

if __name__=='__main__':unittest.main()
