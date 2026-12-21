import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from . import cut_media as media, native_review as native, review_ops as ops
from .cut_project import Project
from .review_panel import EXAMPLE,A_SHA,B_SHA,C_SHA,REVISED


class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src=media.inspect(media.DEMO/'Welcome.mp4')

    def setUp(self):
        self.p=p=Project(edit=True,export=True)
        p.sources=[self.src]
        p.replace(EXAMPLE)

    def test_actual_review(self):
        self.assertEqual(A_SHA,self.src['sha'])
        out=media.inspect(media.DEMO/'Welcome-B.mp4')
        self.assertEqual((out['sha'],out['frames'],out['audio']),(B_SHA,360,True))
        p=self.p
        request,reason,i=ops.plan(p,1,'推得太猛了，慢一点','向导')
        self.assertEqual(i,1)
        self.assertIn('帧差',reason)
        self.assertEqual(p.rows,EXAMPLE)
        p.call('confirm',version=p.version,token=request['token'])
        self.assertEqual(p.rows[1]['review']['zoom'],105)
        self.assertEqual(p.rows,REVISED)
        self.assertEqual(media.digest(media.DEMO/'Welcome-C.mp4'),C_SHA)
        with TemporaryDirectory() as td:
            path=Path(td)/'审片.jjcut'
            p.save(path)
            q=Project.open(path)
            self.assertEqual(p.rows,q.rows)
            q.call('rollback',version=q.version)
            self.assertEqual(q.rows,EXAMPLE)

    def test_top_guard(self):
        req,why,i=ops.plan(self.p,0,'第二镜太远了，推近','向导')
        self.assertEqual(i,1)
        self.assertIn('上下沿',why)
        self.assertEqual(req['rows'][i]['review']['zoom'],105)

    def test_story(self):
        proposal,_,_=ops.plan(self.p,1,'自动编排','',sequence=True)
        self.assertEqual([c['review']['motion'] for c in proposal['rows']],['still','push','pull'])
        self.assertEqual([c['review']['role'] for c in proposal['rows']],['向导']*3)

    def test_no_cloud_and_no_unrelated_shot(self):
        p=self.p
        p.rows[2]['review']['role']='访客'
        with patch.object(ops.llm,'saved_key',side_effect=AssertionError):
            request,_,_=ops.plan(p,1,'保持静止','向导',group=True)
        self.assertEqual(request['rows'][2],p.rows[2])
        self.assertEqual(request['rows'][1]['review']['motion'],'still')
        p.full(0)
        self.assertRaises(ValueError,p.call,'confirm',version=p.version,token=request['token'])

    def test_ambiguous(self):
        for t in ('第三镜和第一镜推近','第0镜推近','第十二镜','第9镜','第1镜\n推近'):
            self.assertRaises(ValueError,ops.target,t,0,self.p.rows)
        self.assertRaises(ValueError,ops.local,'推近然后拉远',native.DEFAULT,{})
        self.assertRaises(ValueError,ops.local,'换脸再推近',native.DEFAULT,{})

    def test_constraints(self):
        stats=dict(frames=120,edge=15,brightness=[22,180,140],change=30)
        self.assertEqual(ops.guard('push',115,stats)[:2],('push',103))
        self.assertEqual(ops.guard('pull',108,dict(stats,frames=12))[:2],('still',100))
        self.assertRaises(ValueError,native.validate,dict(native.DEFAULT,motion='focus',zoom=116))
        with patch.object(ops.llm,'saved_key',return_value=''),patch.object(ops.llm,'request_json') as model:
            for answer in [dict(motion='push',zoom=112,reason='x',code='abc'),
                           dict(motion='upload',zoom=104,reason='x'),dict(motion='push',zoom=250,reason='x')]:
                model.return_value=answer
                self.assertRaises(ValueError,ops.direction,'反馈',native.DEFAULT,stats,True)
                self.assertEqual(set(model.call_args.args[2]),{'feedback','metrics','prior'})

    def test_copies_and_guard(self):
        with TemporaryDirectory() as td,patch.dict('os.environ',APPDATA=td):
            p=self.p
            p.rows[1]['review']['note']='"); print("untrusted") --'
            job=native.prepare(td,p.sources,p.rows,add_menu=True)
            code=(job/'Review.lua').read_text('utf8')
            self.assertNotIn('untrusted',code)
            self.assertIn('endFrame=s[3]}',code)
            self.assertIn('if old then',code)
            self.assertEqual(len(list(job.glob('*.mp4'))),1)
            self.assertEqual(media.digest(job/'media-00.mp4'),A_SHA)
            menu=next(Path(td).rglob('JingJian Review.lua'))
            menu.write_text('other','utf8')
            self.assertRaises(ValueError,native.prepare,td,p.sources,p.rows,add_menu=True)
            self.assertEqual(menu.read_text(),'other')
            self.assertRaises(ValueError,native.returned,job,p.sources,p.rows[:-1])

    def test_exclusion_short_cues(self):
        idx=dict(sourceSha=A_SHA,cuts=[0,360],cues=[[10,60,'光线 柔和'],[140,180,'夜晚']])
        self.assertEqual(media.recommend(self.src,idx,'光线 柔和')[0]['words'],['光线','柔和'])
        self.assertRaises(ValueError,media.recommend,self.src,idx,'光线 -夜晚')

    def test_readonly(self):
        t=self.p.timeline()
        t[1]['clip']['review']['motion']='still'
        self.assertEqual(self.p.rows,EXAMPLE)
        self.p.call('edit',version=self.p.version,kind='split',i=1,arg=60)
        self.assertEqual(self.p.rows[2]['review'],EXAMPLE[1]['review'])
