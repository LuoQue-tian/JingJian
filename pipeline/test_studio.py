import tempfile, unittest
from pathlib import Path
from .studio import Build,grade_map
from .titles import captions

class Cache(unittest.TestCase):
    def setUp(self):
        scope=tempfile.TemporaryDirectory()
        self.addCleanup(scope.cleanup)
        self.folder=Path(scope.name)
        self.b=Build(self.folder)
        self.calls=0
    def generate(self,tmp):
        self.calls+=1
        (tmp/'demo').write_bytes(b'sample')
    def build(self,key=1):
        return self.b.stage('video',[key],['demo'],self.generate)
    def test_reuse_and_repair(self):
        first=self.build()
        self.assertEqual(first,self.build())
        self.assertEqual(1,self.calls)
        (first/'demo').write_bytes(b'broken')
        self.assertEqual(b'sample',(self.build()/'demo').read_bytes())
        self.assertEqual(2,self.calls)
        (first/'receipt.json').write_text('{}')
        self.build()
        self.assertEqual(3,self.calls)
    def test_keep_previous_variant(self):
        first=self.build()
        second=self.build(2)
        self.assertNotEqual(first,second)
        self.assertEqual(first,self.build())
        self.assertEqual(self.calls,2)
    def test_interrupted(self):
        def fail(tmp):
            self.generate(tmp)
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.b.stage('video',[1],['demo'],fail)
        self.assertFalse(list(self.folder.rglob('receipt.json')))
        self.build()
        self.assertEqual(2,self.calls)
    def test_empty_output(self):
        with self.assertRaises(ValueError):
            self.b.stage('empty',[],['out'],lambda tmp:(tmp/'out').touch())
    def test_grade(self):
        for spec in [['1=nan'],['1=-1'],['3=1'],['1=0','1=1']]:
            with self.assertRaises(ValueError):grade_map(spec,[1])
        self.assertEqual({1:0.0},grade_map(['1=0'],[1]))
    def test_titles(self):
        cues=[dict(start=i*96000,stop=i*96000+36000) for i in range(9)]
        story=[[2*i,'Look closely.', '仔细看。','',''] for i in range(9)]
        captions(story,cues,self.folder)
        self.assertEqual(9,(self.folder/'Bilingual.ass').read_text('utf8').count(',En,,'))
        self.assertEqual(9,(self.folder/'Chinese.srt').read_text('utf8').count('-->'))
        for value in ['','{bad}',r'\N','词'*50]:
            story[-1][2]=value
            with self.assertRaises(ValueError):captions(story,cues,self.folder)

