"""R3 typed requests, capability scope, durable revisions and media lifetime."""
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from . import edit_tools as tools
from .quick_edit import Conflict, ag, wf, ranges


class ToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.run_id = wf.read(ag.ROOT/'demo.json')['run']
        for part in ('runs', 'deliveries'):
            shutil.copytree(ag.ROOT/part/cls.run_id, cls.root/part/cls.run_id)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def session(self, **grants):
        return tools.Session(self.root, self.run_id, **grants)

    def setUp(self):
        self.client = self.session(edit=True)
        self.client.call('rollback', version=self.client.version)
        self.token = self.client.version

    def request(self, client, op, **args):
        return tools.response(client, json.dumps(dict(op=op, **args)), self.root)

    def test_default_view_only(self):
        reader = self.session()
        for op in ['edit','rollback','export']:
            reply = self.request(reader, op, version=self.token, edit=True, export=True)
            self.assertEqual(reply['error'],'denied')
        self.assertEqual(reader.call('shot',shot='s02',version=self.token),reader.call('timeline')[1])

    def test_export_and_edit_are_independent(self):
        exporter = self.session(export=True)
        with self.assertRaises(PermissionError):
            exporter.call('rollback',version=self.token)
        with self.assertRaises(PermissionError):
            self.client.call('export',version=self.token)
        with self.assertRaises(PermissionError):
            self.session(edit='true').call('rollback',version=self.token)

    def test_untrusted_fields(self):
        for op in ('upload','publish','play','__dict__','_save','../shot',[],None):
            self.assertEqual(self.request(self.client,op)['error'],'invalid')
        for fields in [dict(root='..'),dict(grants=['export']),dict(text='abc'),dict(run='0'*64)]:
            self.assertEqual(self.request(self.client,'rollback',version=self.token,**fields)['error'],'invalid')
        for shot in (None,1,[],'../'):
            self.assertEqual(self.request(self.client,'shot',version=self.token,shot=shot)['error'],'invalid')
        self.assertEqual(self.token,self.session().version)

    def test_wrong_run_or_revision(self):
        for version in (None,False,0,self.token+'9','0'*64+':'+self.token.split(':')[1]):
            reply=self.request(self.client,'edit',version=version,shot='s02',text='月亮。')
            self.assertEqual(reply['error'],'conflict')
        self.assertEqual(self.token,self.session().version)

    def test_replayed_request_rejected(self):
        request = dict(version=self.token,shot='s02',text='月亮消失了。')
        first=self.request(self.client,'edit',**request)
        self.assertTrue(first['ok'])
        self.assertEqual(self.request(self.client,'edit',**request)['error'],'conflict')
        fresh=self.session()
        self.assertEqual(fresh.version,first['version'])
        self.assertEqual(fresh.call('timeline')[1]['zh'],request['text'])

    def test_conflict_then_explicit_refresh(self):
        stale = self.session(edit=True)
        self.client.call('edit',version=self.token,shot='s02',text='看不见了。')
        for name, params in [('rollback',{}),('shot',dict(shot='s02')),('preview',dict(start=0,end=1))]:
            with self.assertRaises(Conflict):
                stale.call(name,version=self.token,**params)
        self.assertEqual(stale.call('timeline')[1]['zh'],'看不见了。')
        self.assertEqual(stale.version,self.client.version)

    def test_invalid_request_stream_recovers(self):
        buf = io.StringIO()
        tools.serve(self.client,io.BytesIO(b'bad\n[]\n{"op":"timeline"}\n'),buf)
        self.assertEqual([json.loads(s)['ok'] for s in buf.getvalue().splitlines()],[False,False,True])

    def test_preview_lifetime_and_no_player(self):
        args = dict(op='preview',version=self.token,start=0,end=1)
        output=io.StringIO()
        with patch.object(ranges,'encode',return_value=b'clip'),patch.object(ranges,'play') as player:
            tools.serve(self.client,io.StringIO(json.dumps(args)+'\n'),output)
            player.assert_not_called()
        reply=json.loads(output.getvalue())
        self.assertFalse(Path(reply['result'][0]['path']).exists())

    def test_no_stale_media_returned(self):
        other=self.session(edit=True)
        def change(*args):
            other.call('edit',shot='s01',text='改。',version=self.token)
            return b'stale'
        with patch.object(ranges,'encode',side_effect=change):
            result=self.request(self.client,'preview',start=0,end=1,version=self.token)
        self.assertEqual(result['error'],'conflict')
        self.assertNotIn('result',result)

    def test_source_changed_between_open_and_write(self):
        editor = self.session(edit=True,export=True)
        clip = editor.draft.package/'02-s02.mp4'
        data = clip.read_bytes()
        try:
            clip.write_bytes(b'drift')
            with self.assertRaises(ValueError):
                editor.call('edit',version=self.token,shot='s02',text='云。')
            with patch.object(ag,'run') as render, self.assertRaises(ValueError):
                editor.call('export',version=self.token)
            render.assert_not_called()
            self.assertEqual(editor.version,self.token)
        finally:
            clip.write_bytes(data)
