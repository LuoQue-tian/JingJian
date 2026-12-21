import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from . import storyboard as sb


class StoryTests(unittest.TestCase):
    def setUp(self):
        self.d = sb.propose('用动画讲解 Orbit', sb.AUDIENCES[0])

    def test_local(self):
        with patch.object(sb.cloud,'request_json',side_effect=AssertionError):
            for word in sb.WORDS:
                for index, audience in enumerate(sb.AUDIENCES):
                    d = sb.propose('给我讲 '+word,audience)
                    self.assertEqual(len(d['shots']), 3+index)
                    self.assertTrue(all(all(row.values()) for row in d['shots']))
            for theme in ('未知词','orbit and rhythm'):
                with self.assertRaises(ValueError):
                    sb.propose(theme,sb.AUDIENCES[0])

    def test_bounded_cloud(self):
        response = {k:self.d[k] for k in ('word','style','shots')}
        envelope = dict(choices=[dict(finish_reason='stop', message=dict(content=json.dumps(response)))])
        with patch.object(sb.cloud,'saved_key',return_value='sk-'+'x'*18), \
             patch.object(sb.cloud.http.client,'HTTPSConnection') as connect:
            conn = connect.return_value
            reply = conn.getresponse.return_value
            reply.status = 200
            reply.read.return_value = json.dumps(envelope).encode()
            self.assertEqual(sb.propose(self.d['theme'],self.d['audience'],online=True), self.d)
            conn.request.assert_called_once()
            body = json.loads(conn.request.call_args.kwargs['body'])
            self.assertEqual(json.loads(body['messages'][1]['content']),{k:self.d[k] for k in ('theme','audience')})
            self.assertEqual(body['max_tokens'],1200)
            self.assertNotIn('tools',body)
            with self.assertRaises(ValueError):
                sb.propose('sk-'+'a'*20,sb.AUDIENCES[0],online=True)
            conn.request.assert_called_once()

    def test_untrusted_response(self):
        result = {k:self.d[k] for k in ('word','style','shots')}
        for extra in [dict(command='upload'),dict(word='other'),dict(style='path'),dict(shots=[]),
                      dict(shots=[dict(result['shots'][0],tool='save')]*3)]:
            with patch.object(sb.cloud, 'request_json', return_value=dict(result,**extra)), \
                 patch.object(sb.cloud,'saved_key',return_value=''), self.assertRaises(ValueError):
                sb.propose('Orbit',sb.AUDIENCES[0],online=True)

    def test_only_changed_decisions(self):
        original = sb.review(self.d)[-1]
        for key,value,wanted in [('music','电子轻拨弦',{'配乐'}),('style','beat',{'风格'}),
                                 ('audience',sb.AUDIENCES[1],{'主题','稿件'}),('zh','试一下',{'稿件'}),
                                 ('need','新素材',{'稿件','风格'})]:
            draft = deepcopy(self.d)
            (draft if key in draft else draft['shots'][0])[key] = value
            new = sb.review(draft)[-1]
            self.assertEqual({k for k in original if new[k]!=original[k]},wanted)
            with patch.object(sb.ag,'run') as run, self.assertRaises(ValueError):
                sb.produce(None,draft,original)
            run.assert_not_called()

    def test_no_implicit_permission(self):
        for key in sb.CHOICES:
            approval = sb.review(self.d)[-1]
            del approval[key]
            with self.assertRaises(ValueError):
                sb.produce(None,self.d,approval)

    def test_versions(self):
        with TemporaryDirectory() as tmp:
            one = sb.archive(Path(tmp),self.d)
            self.d['shots'][1]['en']='To orbit is to move around a center.'
            two = sb.archive(Path(tmp),self.d)
            self.assertNotEqual(sb.restore(one),sb.restore(two))
            self.assertNotIn('approved',sb.restore(two))
            one.write_bytes(two.read_bytes())
            with self.assertRaises(ValueError):
                sb.restore(one)

    def test_edit_preserves_choices(self):
        with TemporaryDirectory() as tmp:
            self.d['style'] = 'veil'
            self.d['audience'] = sb.AUDIENCES[1]
            with patch.object(sb.ag,'run',return_value=dict(run='test',plan='test')) as run:
                sb.produce(Path(tmp),self.d,sb.review(self.d)[-1])
                self.assertEqual(run.call_args.kwargs['style'],'veil')
                self.assertEqual(run.call_args.kwargs['music'],'暖调琶音')
                self.assertEqual(run.call_args.kwargs['audience'],sb.AUDIENCES[1])
                self.assertIn('locked',run.call_args.kwargs)
