"""R4.1 contract tests. No socket, real key, or persistent credential required."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch
from .dialogue import cloud, Dialogue, Conflict
from .edit_tools import Session, ag, wf

TOKEN = 'sk-' + 'offline-test-'*3
ROW = dict(seconds=4, id='s02', en='It obscures the moon.', zh='它遮住了月亮。',
           asset='private-asset', clip='private-video')


def envelope(text='月亮被云遮住了。', **extra):
    content = dict(action='suggest', text=text)
    content.update(extra)
    return json.dumps(dict(choices=[dict(finish_reason='stop',
        message=dict(content=json.dumps(content)))])).encode()


class Api(unittest.TestCase):
    def setUp(self):
        mock = patch.object(cloud.http.client,'HTTPSConnection')
        self.connect = mock.start()
        self.addCleanup(mock.stop)
        self.client = self.connect.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = envelope()

    def test_minimum_payload(self):
        self.assertEqual(cloud.suggest(TOKEN,'改写这句', ROW), ('suggest','月亮被云遮住了。'))
        self.connect.assert_called_once_with('api.deepseek.com',timeout=75)
        self.client.request.assert_called_once()
        args = self.client.request.call_args
        self.assertEqual(args.args,('POST','/chat/completions'))
        data=json.loads(args.kwargs['body'])
        self.assertNotIn(TOKEN,json.dumps(data))
        self.assertEqual(set(json.loads(data['messages'][1]['content'])),{'en','zh','instruction','previous','max_chars'})
        self.assertNotIn('private-',str(data))
        self.assertNotIn('tools',data)
        self.assertEqual(data['model'],'deepseek-flash')
        self.assertEqual(data['response_format']['type'],'json_object')
        self.client.close.assert_called_once()

    def test_secret_not_sent_in_content(self):
        for item in [TOKEN, 'Bearer token']:
            with self.assertRaises(ValueError):
                cloud.suggest(TOKEN,item,ROW)
        self.connect.assert_not_called()

    def test_http_errors_no_redirect_no_retry(self):
        for status in (301,307,400,401,402,429,500):
            self.response.status=status
            with self.assertRaises(ValueError) as err:
                cloud.suggest(TOKEN,'这句再短一点',ROW)
            self.assertNotIn(TOKEN,str(err.exception))
        self.assertEqual(self.client.request.call_count,7)
        self.response.read.assert_not_called()

    def test_timeout_sanitized(self):
        self.client.request.side_effect=TimeoutError(TOKEN)
        with self.assertRaises(ValueError) as err:
            cloud.suggest(TOKEN,'这句再短一点',ROW)
        self.assertNotIn(TOKEN,str(err.exception))
        self.client.request.assert_called_once()

    def test_invalid_output(self):
        for body in (b'', b'{}', b'{"choices":[]}',envelope(text=' '),envelope(text=TOKEN),
                     envelope(text='词'*17),envelope(op='export'),envelope(action='upload'),
                     envelope(shot='s03'),envelope(text=None),envelope(text='a\nb'),
                     envelope().replace(b'"stop"',b'"length"')):
            self.response.read.return_value=body
            with self.assertRaises(ValueError):
                cloud.suggest(TOKEN,'这句口语一点',ROW)


class Conversation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.temp.name)
        cls.run_id=wf.read(ag.ROOT/'demo.json')['run']
        for part in ['runs','deliveries']:
            shutil.copytree(ag.ROOT/part/cls.run_id,cls.root/part/cls.run_id)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.tools=Session(self.root,self.run_id,edit=True)
        self.tools.call('rollback',version=self.tools.version)
        self.chat=Dialogue(self.tools)
        self.old=self.tools.version
        fake=patch.object(cloud,'suggest',return_value=('suggest','云遮住了月亮。'))
        self.ask=fake.start()
        self.addCleanup(fake.stop)

    def say(self,text):
        return self.chat.submit(text,'s02',TOKEN)

    def test_edit_and_single_undo_stay_local(self):
        self.say('第一镜改成“白云飘走。”')
        result=self.say('把第二镜的中文字幕改成「月亮不见了。」')
        self.assertEqual(result.kind,'edited')
        self.assertEqual(self.say('撤销').text,ROW['zh'])
        self.assertEqual(self.tools.call('timeline')[0]['zh'],'白云飘走。')
        with self.assertRaises(Conflict):
            self.say('撤销')
        self.ask.assert_not_called()

    def test_no_guess(self):
        for text in ['改成你好','把第2句和第3句精简','第0镜改成你好','第4句短一点','这句改成“未完成',
                     '第一镜改成'+TOKEN,'第1镜改成“{x}”']:
            with self.assertRaises(ValueError):
                self.say(text)
        self.ask.assert_not_called()
        self.assertEqual(self.old,self.tools.version)

    def test_focus(self):
        for text in ['查看第一镜','跳到S01','第1个镜头']:
            reply=self.say(text)
            self.assertEqual((reply.kind,reply.shot),('focus','s01'))
        self.ask.assert_not_called()
        self.assertEqual(self.old,self.tools.version)

    def test_adopt_and_replay(self):
        first=self.say('第二句改得自然点')
        self.assertEqual(self.old,self.tools.version)
        next_one=self.say('再短一点')
        self.assertEqual(self.ask.call_args.args[-1],first.text)
        with self.assertRaises(Conflict):
            self.chat.apply(first)
        self.assertEqual(self.chat.apply(next_one).kind,'edited')
        with self.assertRaises(Conflict):
            self.chat.apply(next_one)

    def test_inflight_conflict(self):
        def race(*_):
            other=Session(self.root,self.run_id,edit=True)
            other.call('edit',shot='s02',text='其他窗口。',version=self.old)
            return 'suggest','过期内容。'
        self.ask.side_effect=race
        with self.assertRaises(Conflict):
            self.say('当前字幕更自然些')
        self.assertEqual(self.tools.call('timeline')[1]['zh'],'其他窗口。')

    def test_answer_is_read_only(self):
        self.ask.return_value=('answer','可以把这句话缩短。')
        ans=self.say('这句为什么这么写？')
        with self.assertRaises(Conflict):
            self.chat.apply(ans)
        self.assertEqual(self.tools.version,self.old)

    def test_read_only_host(self):
        read=Dialogue(Session(self.root,self.run_id))
        with self.assertRaises(PermissionError):
            read.submit('第二镜改成“新字幕。”','s01')

    def test_stale_proposal(self):
        option=self.say('第二镜简短一点')
        self.tools.call('edit',version=self.old,shot='s01',text='新内容。')
        with self.assertRaises(Conflict):
            self.chat.apply(option)
        self.assertEqual(self.tools.call('timeline')[1]['zh'],ROW['zh'])
