import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import resolve_client as client,resolve_link as link,resolve_mcp as mcp
from .resolve_panel import report


class ResolveTests(unittest.TestCase):
    def test_handshake(self):
        server=mcp.Server()
        def send(n):return server.dispatch({'jsonrpc':'2.0','id':1,'method':n})
        self.assertIn('error',send('tools/list'))
        init=server.dispatch(dict(jsonrpc='2.0',id=2,method='initialize',params={'protocolVersion':'2025-06-18'}))
        self.assertEqual(init['result']['protocolVersion'],'2025-06-18')
        self.assertIn('error',send('tools/list'))
        self.assertIsNone(server.dispatch(dict(jsonrpc='2.0',method='notifications/initialized')))
        self.assertEqual(len(send('tools/list')['result']['tools']),8)
        self.assertEqual(len(send('prompts/list')['result']['prompts']),3)
        self.assertIn('error',send('run_lua'))

    def test_stdio(self):
        d=client.call('inspect_example',{})
        self.assertIn('离线示例',report(d))
        self.assertEqual(d['audit'],dict(passed=True,issues=[],segments=3,checked=24))
        with self.assertRaises(ValueError):client.call('run_lua',{})

    def test_intents(self):
        self.assertEqual(client.intent('请跳到第二镜末尾'),('focus_shot',{'shot':2,'anchor':'end'}))
        self.assertEqual(client.intent('定位第64镜头中间')[1]['shot'],64)
        self.assertEqual(client.intent('现在渲染好了吗？')[0],'render_status')
        for s in ('不要跳到第二镜末尾','定位第65镜末尾','跳到第二镜开头然后删掉','定位到第二镜','执行脚本'):
            with self.assertRaises(ValueError):client.intent(s)

    def test_invalid(self):
        for name,args in [('audit_tracks',dict(path='x')),('focus_shot',dict(shot=True,anchor='start')),
                          ('focus_shot',dict(shot=0,anchor='end')),('focus_shot',dict(shot=1,anchor='bad')),
                          ('focus_shot',dict(shot=2)),('run_lua',dict(code='x')),('delete_project',{})]:
            with self.assertRaises(ValueError):mcp.execute(name,args)

    def test_pair(self):
        data=mcp.execute('inspect_example',{})
        self.assertFalse(mcp.audit_pair(data)['passed'])
        data.update(video=1,audio=1,tracks=[data['tracks'][0],data['tracks'][5]])
        for t in data['tracks']:
            t['items'][0]['source']=450
        self.assertTrue(mcp.audit_pair(data)['passed'])
        self.assertFalse(mcp.audit(data)['passed'])
        data['tracks'][1]['items'][0]['source']=451
        with patch.object(link,'request',return_value=data) as call:
            self.assertFalse(mcp.execute('audit_pair',{})['audit']['passed'])
            call.assert_called_once_with('audit_tracks')
        with self.assertRaises(ValueError):mcp.execute('audit_pair',{'file':'x'})

    def test_audit(self):
        def bad(f):
            d=mcp.execute('inspect_example',{})
            f(d['tracks'])
            self.assertFalse(mcp.audit(d)['passed'])
        bad(lambda tracks:tracks.pop())
        bad(lambda tracks:tracks[1]['items'][0].update(source=1))
        bad(lambda tracks:tracks[2]['items'][1].update(a=121))
        bad(lambda tracks:tracks[6]['items'][0].update(enabled=False))
        bad(lambda tracks:tracks[7].update(enabled=False))
        bad(lambda tracks:tracks[5].update(name='actor.mov'))

    def test_template(self):
        body=(link.BASE/'resolve'/link.NAME).read_bytes().replace(b'\r\n',b'\n')
        self.assertEqual(hashlib.sha256(body).hexdigest(),link.HASH)
        for value in (b'loadfile(',b'loadstring(',b'os.execute',b'io.open',b':SavePrefs(',b':SetPrefs(',
                      b':SetCurrentTimeline(',b':Delete',b':StartRendering(',b':SaveProject('):
            self.assertNotIn(value,body)
        self.assertIn(b'st.bound==id',body)

    def test_unconnected_and_timeout(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(link,'ROOT',Path(tmp)):
            with self.assertRaises(ValueError):mcp.execute('audit_tracks',{})
            sid='123abcde'
            (link.ROOT/('hello-'+sid+'.otio')).touch()
            with self.assertRaisesRegex(ValueError,'未收到'):link.request('resolve_status',timeout=.01)
            self.assertFalse((link.ROOT/sid/'ready').exists())
            (link.ROOT/sid/'closed').touch()
            with self.assertRaises(ValueError):link.session()

    def test_receipt(self):
        def tr(v):return dict(value=v,rate=30)
        def rg(a,n):return dict(start_time=tr(a),duration=tr(n))
        clip=dict(OTIO_SCHEMA='Clip.2',enabled=True,source_range=rg(0,120))
        t=dict(kind='Video',name='scene.mp4',enabled=True,children=[clip])
        data=dict(global_start_time=tr(108000),tracks=dict(children=[t],markers=[
            dict(name='S1 / still 100%',marked_range=rg(0,1))]))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'r42-5-ok_0123456789_01000329_120_21.2.1.7_edit_0_none.otio'
            p.write_text(json.dumps(data))
            def parse(prefix='r42-5-',anchor='end'):
                return link.unpack(p,prefix,'focus_shot',1,anchor)
            self.assertEqual(parse()['frame'],119)
            with self.assertRaises(ValueError):parse('r43-5-')
            with self.assertRaises(ValueError):parse(anchor='start')
            data['tracks']['markers'].clear()
            p.write_text(json.dumps(data))
            with self.assertRaises(ValueError):parse()

    def test_install(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(link,'FUSION',Path(tmp)/'Fusion'),patch.object(link,'ROOT',Path(tmp)/'signals'):
            target=Path(link.install())
            self.assertNotIn(b'@@JJ_ROOT@@',target.read_bytes())
            target.write_text('unmanaged')
            with self.assertRaises(ValueError):link.install()
            self.assertEqual(target.read_text(),'unmanaged')
