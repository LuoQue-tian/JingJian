import unittest, tempfile, copy, uuid
from pathlib import Path
from PIL import Image
from . import shelf as s, lab, studies, feedback, voiceflow as wf

class Library(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp=Path(t.name)
        self.root=self.tmp/'out'
        self.path=self.tmp/'tiny.png'
        Image.new('RGB',(10,10),'red').save(self.path)
        self.r=dict(kind='part',id='part.wing@1',scope='internal-preview',size=[10,10],anchor=[5,5],
                    recipe={},source='pipeline/nocturne.py',file=self.path.name,sha256=wf.digest(self.path),tags=['a'],title='red')
        s.install(self.root,self.tmp,[self.r])
        self.lock=s.select([self.r['id']],self.root)
    def test_lock(self):
        with self.assertRaises(ValueError):s.resolve({'part.wing@1':'other'},self.root)
        self.assertEqual(len(s.resolve(self.lock,self.root)),1)
    def test_rights(self):
        with self.assertRaises(ValueError):s.resolve(self.lock,self.root,'publish')
    def test_dependency(self):
        c=dict(self.r,id='character.bird@1',kind='character',recipe={'depends':['part.wing@1']})
        s.install(self.root,self.tmp,[c])
        self.assertEqual(len(s.select([c['id']],self.root)),2)
    def test_damaged(self):
        s.resolve(self.lock,self.root)[self.r['id']].write_bytes(b'bad')
        with self.assertRaises(ValueError):s.resolve(self.lock,self.root)
    def test_version_bump(self):
        old=wf.digest(self.root/'catalog.json')
        with self.assertRaises(ValueError):s.install(self.root,self.tmp,[dict(self.r,anchor=[1,1])])
        self.assertEqual(wf.digest(self.root/'catalog.json'),old)
        s.install(self.root,self.tmp,[dict(self.r,anchor=[1,1],id='part.wing@2')])
        self.assertEqual(len(s.resolve(self.lock,self.root)),1)
    def test_boundary(self):
        with self.assertRaises(ValueError):s.file_at(self.root,'../tiny.png')
        with self.assertRaises(ValueError):s.inspect(self.tmp,dict(self.r,anchor=[10,10]))
    def test_catalog(self):
        self.assertFalse(s.audit()['source_drift'])
        for k in studies.KEYS:s.resolve(s.select(studies.KEYS[k]))

class Study(unittest.TestCase):
    def setUp(self):
        self.suite=wf.read(s.ROOT/'index.json')
        self.doc=dict(format=1,review=str(uuid.uuid4()),version=self.suite['version'],order=[0,1,0,1],answers={})
        for i,p in enumerate(self.suite['pairs']):
            self.doc['answers'][p['id']]=dict(choice='AB'[i%2],order=i%2,pair=p['hash'],reason='',frame=13)
    def poll(self,*docs):return feedback.aggregate(self.suite,docs)
    def test_no_votes(self):
        self.assertEqual(self.poll()['status'],'no-evidence')
        self.assertIsNone(self.poll()['motion_candidate'])
    def test_unblind_dedup(self):
        r=self.poll(self.doc,copy.deepcopy(self.doc))
        self.assertEqual(r['motion_candidate'],'linear')
        self.assertEqual(r['sessions'],1)
        self.assertFalse(r['promoted'])
    def test_conflict(self):
        second=copy.deepcopy(self.doc)
        second['answers']['lens']['choice']='A'
        with self.assertRaises(ValueError):self.poll(self.doc,second)
        self.assertIsNone(self.poll(second)['motion_candidate'])
    def test_wrong_media(self):
        for item in [dict(order=1),dict(pair='unknown'),dict(choice='yes'),dict(frame=-2)]:
            d=copy.deepcopy(self.doc)
            d['answers']['sweep'].update(item)
            with self.assertRaises(ValueError):self.poll(d)
    def test_motion(self):
        for topic in studies.KEYS:
            for shape in ('linear','smooth'):
                x=[studies.position(n,topic,shape) for n in range(studies.COUNT[topic])]
                self.assertEqual((x[0],x[-1]),(0,1))
                self.assertEqual(x,sorted(x))
    def test_contamination(self):
        m=dict(count=3,frames=['a','b','c'],caption_sha256='w',audio_sha256='h',settings={'curve':'linear','dy':0})
        other=dict(m,frames=['a','q','c'],settings={'curve':'smooth','dy':0})
        self.assertEqual(lab.compare(m,other,'curve')['changed_frames'],1)
        for broken in [dict(frames=['b','b','c']),dict(audio_sha256='j'),dict(caption_sha256='z'),dict(settings={'curve':'smooth','dy':1})]:
            with self.assertRaises(ValueError):lab.compare(m,dict(other,**broken),'curve')
    def test_real_pairs(self):
        index=wf.read(lab.ROOT/'tests.json')
        self.assertEqual(len(index['tests']),4)
        for t in index['tests']:
            s.resolve(t['lock'])
            for item in t['variants']:
                p=lab.ROOT/item['file']
                self.assertEqual(wf.digest(p),item['sha256'])
                self.assertEqual(lab.encoded_audio(p),t['qc']['audio'])
            pair=next(x for x in self.suite['pairs'] if x['id']==t['id'])
            self.assertEqual(wf.digest(s.ROOT/pair['file']),pair['hash'])

