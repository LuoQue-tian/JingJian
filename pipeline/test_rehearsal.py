"""G2 only. Read G1's pinned evidence, never run another phase or use a network."""
import unittest,os,json,sqlite3,tempfile,re,sys
from pathlib import Path
from xml.etree import ElementTree as ET
from . import offline_draft as d,rehearsal as sim,accept_rehearsal as qa

class Rehearsal(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.t=d.TOPICS[0]
        self.src=qa.evidence_copy(self.root,self.t)
        self.store=sim.Ledger(self.root/'work',self.src)
    def test_subtitle_hashes(self):
        for topic in d.TOPICS:
            doc,files=d.draft(topic)
            proof,_=d.evidence(topic)
            source=next(i['detail']['files'] for i in proof['items'] if i['id']=='manifest')
            for name in ['Chinese.srt','English.srt']:
                self.assertEqual(d.sha(files[name]),source[name]['observed'])
                self.assertEqual(files[name].count(b' --> '),4)
            self.assertEqual(doc['video']['sha256'],source[topic+'.mp4']['expected'])
            self.assertFalse(doc['video']['included'])
    def test_transcription_drift(self):
        with self.assertRaises(d.Halt):d.subtitles(self.t,1,[dict(startMs=0,endMs=100)]*4,'stale')
    def test_vector(self):
        for topic in d.TOPICS:
            raw=d.cover(topic);svg=ET.fromstring(raw)
            self.assertEqual(svg.attrib['viewBox'],'0 0 1080 1920')
            self.assertIn(topic.lower(),''.join(svg.itertext()))
            self.assertNotIn(b'href=',raw)
            self.assertNotIn(b'<script',raw)
    def test_gates(self):
        for t in d.TOPICS:
            draft,_=d.draft(t);g=draft['gates']
            self.assertEqual(g['technical']['passed'],22)
            self.assertEqual([w['code'] for w in g['technical']['warnings']],['colour-tags','edge-graphics'])
            self.assertEqual({x['status'] for x in g['human']['items']},{'pending'})
            self.assertEqual(g['rights']['scope'],'internal-preview')
            self.assertEqual(g['rights']['status'],'blocked')
            self.assertEqual(g['authorization']['status'],'not-granted')
            self.assertFalse(draft['publishable'])
    def test_only_registered_titles(self):
        for t in ['../','other','resilient',None]:
            with self.assertRaises(d.Halt):self.store.register(t)
    def test_no_publication_command(self):
        self.assertFalse(hasattr(self.store,'publish'))
        record=self.store.simulate(self.store.register(self.t))
        self.assertTrue(record['simulated'])
        self.assertFalse(record['submission'] or record['realPlatform'])
        self.assertIsNone(record['platformReceipt'])
    def test_missing_input(self):
        for name in ['captions.jpg','edges.jpg','report.json']:
            path=self.src/self.t/name
            raw=path.read_bytes();path.unlink()
            with self.assertRaises(d.Halt):self.store.register(self.t)
            path.write_bytes(raw)
    def test_seal_drift(self):
        p=self.src/'verification/final.json'
        p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaises(d.Halt):self.store.register(self.t)
    def test_pinned_evidence(self):
        ident=self.store.register(self.t)
        self.store.simulate(ident)
        for name in ['captions.jpg','edges.jpg','report.json']:
            path=self.src/self.t/name
            raw=path.read_bytes();path.write_bytes(raw+b' ')
            with self.assertRaises(d.Halt):self.store.simulate(ident)
            path.write_bytes(raw)
    def test_determinism(self):
        first=self.store.register(self.t)
        self.assertEqual(self.store.register(self.t),first)
        self.assertEqual(self.store.simulate(first),self.store.simulate(first))
        self.assertEqual(self.store.trace(first)['effects'],1)
    def test_mutation_after_reserve(self):
        ident=self.store.register(self.t)
        def change(when):
            if when=='reserved':(self.store.snap/ident/'Cover.svg').write_bytes(b'invalid')
        with self.assertRaises(d.Halt):self.store.simulate(ident,change)
        self.assertEqual(self.store.trace(ident)['effects'],0)
    def test_replaced_during_write(self):
        ident=self.store.register(self.t)
        def change(when):
            if when=='uncommitted':(self.store.snap/ident/'draft.json').write_bytes(b'{}')
        with self.assertRaises(d.Halt):self.store.simulate(ident,change)
        self.assertEqual(self.store.trace(ident)['effects'],0)
    def test_changed_gates(self):
        ident=self.store.register(self.t)
        file=self.store.snap/ident/'draft.json'
        doc=json.loads(file.read_bytes())
        doc['gates']['authorization']['permission']='yes'
        file.write_bytes(d.dump(doc))
        with self.assertRaises(d.Halt):self.store.simulate(ident)
    def test_extra_file(self):
        ident=self.store.register(self.t)
        (self.store.snap/ident/'platform-key.txt').write_bytes(b'fake')
        with self.assertRaises(d.Halt):self.store.simulate(ident)
    def test_forged_receipt(self):
        ident=self.store.register(self.t);self.store.simulate(ident)
        with self.store.transaction() as db:db.execute("UPDATE effects SET payload='{}'")
        with self.assertRaises(d.Halt):self.store.simulate(ident)
    def test_missing_effect(self):
        ident=self.store.register(self.t);self.store.simulate(ident)
        with self.store.transaction() as db:db.execute('DELETE FROM effects')
        with self.assertRaises(d.Halt):self.store.simulate(ident)
    def test_expiry_or_revocation(self):
        ident=self.store.register(self.t);self.store.simulate(ident)
        for state,expires in [('revoked',None),('deadline','2000-01-01T00:00:00+00:00'),('grant',None)]:
            with self.store.transaction() as db:db.execute('INSERT OR REPLACE INTO restrictions VALUES(?,?,?)',(ident,state,expires))
            with self.assertRaises(d.Halt):self.store.current(ident)
            with self.assertRaises(d.Halt):self.store.simulate(ident)
    def test_version_conflict(self):
        old=self.store.register(self.t)
        new=self.store.register(self.t,'标题校对版',old)
        with self.assertRaises(d.Halt):self.store.register(self.t,'过期编辑',old)
        with self.assertRaises(d.Halt):self.store.simulate(old)
        with self.assertRaises(d.Halt):self.store.register(self.t,parent=new)
        self.assertEqual(self.store.head(self.t),new)
    def test_before_and_after_commit(self):
        for stage in ['uncommitted','committed']:
            db=sim.Ledger(self.root/stage,self.src)
            ident=db.register(self.t)
            def fail(at):
                if at==stage:raise OSError('test')
            with self.assertRaises(OSError):db.simulate(ident,fail)
            self.assertEqual(db.trace(ident)['effects'],int(stage=='committed'))
            new=sim.Ledger(db.root,self.src)
            new.simulate(ident)
            self.assertEqual(new.trace(ident)['effects'],1)
    def test_integration_receipts(self):
        result=json.loads((qa.VERIFY/'simulation.json').read_bytes())
        for t in d.TOPICS:
            case=result['cases'][t]
            self.assertEqual(len(case['denied']),11)
            self.assertEqual(case['concurrentRepeats'],12)
            for stage in ['uncommitted','committed']:
                self.assertEqual(case[stage]['exit'],73)
                self.assertEqual(case[stage]['after']['effects'],1)

if __name__=='__main__':
    sys.addaudithook(qa.no_network)
    unittest.main()
