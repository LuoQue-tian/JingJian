import unittest
from unittest.mock import patch
import numpy as np
from . import idea as i, idea_producer as p


class IdeaTests(unittest.TestCase):
    def draft(self):
        data=dict(title='风',brief='再试一次',shots=[dict(scene='列车',word='开场',line='灯火。') for _ in range(4)])
        with patch.object(i.deepseek_text,'saved_key',return_value=''),patch.object(i,'lookup') as public, \
             patch.object(i.deepseek_text,'request_json',return_value=data) as paid:
            d=i.propose(i.EXAMPLE,online=True,progress=lambda _:None)
            public.assert_not_called()
            paid.assert_called_once()
        return d

    def test_flash(self):
        d=self.draft()
        self.assertEqual(d['reference']['group'],'遗憾')
        self.assertEqual(d['shots'][0]['word'],'列车')
        self.assertEqual(p.validate(d),18)
        self.assertEqual(d['model'],'deepseek-flash')
        self.assertFalse(d['sources'])

    def test_limits_and_approval(self):
        d=self.draft()
        with self.assertRaisesRegex(ValueError,'变更'):
            p.make(d,'old')
        d['shots'][0]['seconds']=2
        d['shots'][0]['line']='字'*18
        with self.assertRaisesRegex(ValueError,'阅读时间'):
            p.validate(d)
        with self.assertRaises(ValueError):
            i.spec('3分钟纪录片')

    def test_rhythm(self):
        for g in i.PROFILES:
            for n in range(9,61):
                seconds,count=i.spec(f'{n}秒')
                times=i.lengths(seconds,g,count)
                self.assertEqual(sum(times),n)
                self.assertGreaterEqual(min(times),3)
        self.assertGreater(i.research('动作追逐')['peaksPer10s'],i.research('告别')['peaksPer10s'])
        self.assertEqual(i.research('江湖预告片')['style']['id'],'INK')

    def test_vary_and_revise(self):
        shots=[dict(scene='列车',line='候车') for _ in range(4)]
        i.vary(shots)
        self.assertEqual([x['scene'] for x in shots],['列车','题字','列车','题字'])
        self.assertEqual([x['line'] for x in shots],['候车']*4)
        self.assertEqual(i.spec('20秒，改为15秒')[0],15)

    def test_public(self):
        self.assertEqual(i.suggested_search('科普，给小学生讲为什么会发生月食'),'月食')
        self.assertEqual(i.suggested_search('离别的夜晚'),'')
        self.assertEqual(i.suggested_search('不联网，介绍一下中秋节'),'')
        with patch.object(i,'urlopen') as http:
            with self.assertRaises(ValueError):
                i.lookup('sk-'+'123456789123')
            http.assert_not_called()
        with patch.object(i,'lookup',return_value=[{'title':'测试'}]),patch.object(i.deepseek_text,'saved_key',return_value=''),patch.object(i.deepseek_text,'request_json',return_value={}) as run:
            with self.assertRaises(ValueError):
                i.propose('月食原理','月食',online=True,progress=lambda _:None)
            self.assertEqual(run.call_args.args[2]['公开资料'],[{'title':'测试'}])

    def test_renderers(self):
        d=self.draft()
        for k,scene in enumerate(i.SCENES):
            d['shots'][1]['scene']=scene
            d['ratio']=i.RATIO[k%2]
            a=p.Plate(d,1)
            frame=a.frame(.5)
            dims=(1920,1080) if scene in i.RAIL else (1280,720)
            self.assertEqual(frame.size,dims[::-1] if k%2 else dims)
            self.assertTrue(np.array_equal(frame,a.frame(.5)))
            self.assertFalse(np.array_equal(frame,a.frame(.2)),scene)
            if scene in i.RAIL:a.close()

    def test_no_authorization_or_failure_never_switches_model(self):
        with patch.object(i.deepseek_text,'saved_key',return_value=''), \
             patch.object(i.deepseek_text,'request_json',side_effect=ValueError('服务不可用')) as run:
            with self.assertRaisesRegex(ValueError,'确认'):
                i.propose(i.EXAMPLE)
            run.assert_not_called()
            with self.assertRaisesRegex(ValueError,'服务不可用'):
                i.propose(i.EXAMPLE,online=True,progress=lambda _:None)
            run.assert_called_once()

    def test_coverage_is_advisory(self):
        self.assertIn('毕业',i.script_advice(self.draft()))

    def test_neural_pcm(self):
        import wave
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from . import idea_sound
        from types import SimpleNamespace
        with TemporaryDirectory() as td,patch.object(idea_sound,'engine') as engine:
            engine.return_value.generate.return_value=SimpleNamespace(
                samples=np.sin(np.arange(24000)/12)*.3,sample_rate=24000)
            mono=idea_sound.take(Path(td),1,'昨天，她说。','自然')
            self.assertEqual(engine.return_value.generate.call_args.args[0],'昨天她说。')
            with wave.open(str(Path(td)/'line-1.wav')) as wavefile:
                self.assertEqual(wavefile.getnframes(),len(mono))
                self.assertEqual(wavefile.getframerate(),48000)

    def test_montage_no_media_in_prompt(self):
        from . import montage
        plan=montage.propose('坚持的人物混剪')
        with patch.object(i.deepseek_text,'saved_key',return_value=''), \
             patch.object(i.deepseek_text,'request_json',return_value=dict(
                 beats=[dict(intent='停下脚步',query='跑 步') for _ in plan['beats']])) as call:
            result=montage.direct(plan['topic'])
        self.assertEqual(result['model'],'deepseek-flash')
        self.assertEqual(set(call.call_args.args[2]),{'topic','beats'})

    def test_reuse_unchanged_spoken_line(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from . import idea_sound as sound
        with TemporaryDirectory() as td:
            folder=Path(td)/'render'
            folder.mkdir()
            def take(out,i,line,voice):
                sound.speech._write_wav(out/f'line-{i}.wav',sound.speech._to_pcm16(np.array([.25,.32])))
            with patch.object(sound,'take',side_effect=take) as gen:
                a,reused=sound.cached_take(folder,1,'站台。','自然')
                self.assertFalse(reused)
                b,reused=sound.cached_take(folder,2,'站台。','自然')
                self.assertTrue(reused)
                np.testing.assert_array_equal(a,b)
                self.assertFalse(sound.cached_take(folder,3,'站台。','慢读')[1])
                self.assertEqual(gen.call_count,2)

    def test_total_duration_and_manual_choice(self):
        self.assertEqual(i.spec('制作一条30秒的短片，最后2秒淡出。')[0],30)
        self.assertEqual(i.spec('开头3秒留白，最后1秒淡出。')[0],20)
        self.assertEqual(i.spec('全片1分钟，每镜4秒。')[0],60)
        self.assertEqual(i.spec('两镜，时间点在第3秒，片长为18秒。')[0],18)
        self.assertRaises(ValueError,i.spec,'总时长120秒。')
        self.assertEqual(i.spec('总时长120秒。',18)[0],18)
        self.assertRaises(ValueError,i.spec,'1200秒')

    def test_long_input(self):
        self.assertIn('style',i.research('运动'*1800))
        self.assertRaises(ValueError,i.research,'字'*6001)
