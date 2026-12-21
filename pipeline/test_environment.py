"""All probes and UI tests run locally. No install, queue, production media or project state."""
import contextlib,http.client,json,re,sys,tempfile,threading,unittest,subprocess
from pathlib import Path
from unittest.mock import patch,Mock
from . import environment as env, runtime_bins as bins,setup_ffmpeg as helper
V=env.HERE/'settings-work/verification'
@contextlib.contextmanager
def server(s):
    t=threading.Thread(target=s.serve_forever,daemon=True)
    t.start()
    try:yield s
    finally:s.shutdown();s.server_close();t.join()
def request(s,path,token=None,body=None,bad=False):
    host='127.0.0.1:'+str(s.server_port)
    c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=12)
    try:
        headers={'Content-Type':'application/json','Origin':'http://'+('bad' if bad else host),'X-P2-Token':token or ''}
        c.request('POST' if body is not None else 'GET',path,None if body is None else json.dumps(body),headers)
        r=c.getresponse();return r.status,r.read().decode()
    finally:c.close()
def key(s):
    code,html=request(s,'/settings')
    assert code==200 and '__TOKEN__' not in html
    return re.search(r'<script nonce="(\w+)">',html)[1]
class SettingsTests(unittest.TestCase):
    def test_shortcuts(self):
        from . import planning,desk,taskboard
        for app in (planning,desk,taskboard):
            with server(app.serve(None,0)) as s,patch.object(env,'inspect',return_value={'ready':True}):
                self.assertIn('href="/settings"',request(s,'/')[1])
                self.assertEqual(request(s,'/api/environment',key(s),{})[0],200)
    def test_block(self):
        with server(env.serve(0)) as s,patch.object(env,'assist') as install:
            t=key(s);p='/api/setup-ffmpeg';ok={'confirm':'Gyan.FFmpeg'}
            self.assertEqual(request(s,p)[0],405)
            self.assertEqual(request(s,p,'wrong',ok)[0],403)
            self.assertEqual(request(s,p,t,ok,True)[0],403)
            for d in [{},{'confirm':'ffmpeg'},dict(ok,command='test')]:self.assertEqual(request(s,p,t,d)[0],400)
            install.assert_not_called()
    def test_confirmed_helper_only(self):
        with server(env.serve(0)) as s,patch.object(env,'assist',return_value={'message':'stub'}) as start:
            self.assertEqual(request(s,'/api/setup-ffmpeg',key(s),{'confirm':'Gyan.FFmpeg'})[0],200)
            start.assert_called_once_with()
    def test_missing(self):
        with patch.object(env,'pair',return_value=(None,None,'missing')):
            self.assertFalse(env.ffmpeg()[0])
    def test_partial(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);f=root/'ffmpeg.exe';f.touch()
            with patch.object(env,'pair',return_value=(f,root/'ffprobe.exe','test')):
                self.assertFalse(env.ffmpeg()[0])
    def test_path(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);ff=p/'ffmpeg.exe';ff.touch();ff.with_name('ffprobe.exe').touch()
            with patch.object(bins.shutil,'which',return_value=str(ff)):
                self.assertEqual(bins.pair(p/'missing')[0],ff)
                brief=p/'brief.json';brief.write_text(json.dumps({'ffmpeg':str(ff)}))
                self.assertEqual(bins.pair(brief)[2],'项目配置')
    def test_encoder(self):
        with patch.object(env,'pair',return_value=(Path('ffmpeg.exe'),Path('ffprobe.exe'),'test')),patch.object(Path,'is_file',return_value=True),patch.object(env,'run',side_effect=['ffmpeg version 9','ffprobe version 9','','']):
            self.assertIn('libx264',env.ffmpeg()[1])
    def test_optional(self):
        with patch.object(env,'CHECKS',[('resolve','','','选用',lambda:(False,'',''),'')]):
            self.assertTrue(env.inspect()['ready'])
    def test_timeout(self):
        def timeout():raise subprocess.TimeoutExpired('x',1)
        with patch.object(env,'CHECKS',[('python','','','基础',timeout,'')]):
            self.assertFalse(env.inspect()['ready'])
    def test_already_present(self):
        with patch.object(env,'pair',return_value=('installed',None,'')),patch.object(env.subprocess,'Popen') as p:
            self.assertRaises(ValueError,env.assist)
            p.assert_not_called()
    def test_duplicate(self):
        with patch.object(env,'HELPER',Mock(poll=lambda:None)):
            self.assertRaises(ValueError,env.assist)
    def test_voice_missing(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(env.os.environ,{'SPECT_MODELS':td}):
            self.assertFalse(env.voice()[0])
    def test_console_cancel_and_confirm(self):
        with patch.object(Path,'is_file',return_value=True),patch('builtins.print'),patch('builtins.input',side_effect=['','INSTALL','']),patch.object(helper.subprocess,'run') as run:
            helper.main();run.assert_not_called()
            helper.main();run.assert_called_once()
            self.assertEqual(run.call_args.args[0][1:],['install','--id','Gyan.FFmpeg','--exact','--source','winget'])
def browser():
    V.mkdir(parents=True,exist_ok=True)
    data=env.inspect()
    (V/'report.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    print(data['passed'],'of',len(data['rows']),flush=True)
    script="""<script nonce="__TOKEN__">
    async function verify(){
      try{
        while(el('run').disabled)await new Promise(r=>setTimeout(r,50));
        if(!data||document.querySelectorAll('article').length!==6)throw Error('rows');
        el('issues').click();
        if(el('rows').children.length!==Math.max(1,6-data.passed))throw Error('filter');
        el('all').click();await check();
        if(el('rows').children.length!==6||!document.querySelector('[data-id=resolve] a').href.startsWith('https://www.blackmagicdesign.com/'))throw Error('links');
        if(data.passed===6&&document.querySelector('.act button'))throw Error('install');
        document.title='PASS-SETTINGS'
      }catch(e){document.title=String(e)}

    }
    verify()
    </script>"""
    orig=Path.read_text
    def inject(path,*args,**kw):
        value=orig(path,*args,**kw)
        if path.name=='settings.html':value=value.replace('</body>',script+'</body>')
        return value
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td,server(env.serve(0)) as s,patch.object(env,'inspect',return_value=data):
        chrome=Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
        flags=[chrome,'--headless','--disable-gpu','--no-first-run','--mute-audio','--disable-sync','--disable-background-networking','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--no-proxy-server','--user-data-dir='+td,'--window-size=1380,1180','--force-device-scale-factor=0.85','--virtual-time-budget=4500']
        url='http://127.0.0.1:'+str(s.server_port)+'/settings'
        with patch.object(Path,'read_text',inject):
            dom=subprocess.check_output(flags+['--dump-dom',url],timeout=45).decode('utf8')
            result=re.search('<title>(.*?)</title>',dom)[1]
            if result!='PASS-SETTINGS':raise ValueError(result)
        subprocess.run(flags+['--screenshot='+str(V/'settings.png'),url],timeout=45,check=True)
        print(result,flush=True)
        # Simulated missing programs. Block the helper in the server even on a UI test failure.
        data['passed']=4;data['ready']=False
        for row in data['rows']:
            if row['id'] in ('ffmpeg','resolve'):
                row.update(ok=False,version='模拟未安装',detail='隔离测试数据',install=row['id']=='ffmpeg')
        script=script.replace("document.title='PASS-SETTINGS'", """
        el('issues').click();
        if(document.querySelectorAll('article').length!==2)throw Error('missing filter');
        const b=document.querySelector('[data-id=ffmpeg] button');
        if(!b||document.querySelector('[data-id=resolve] button'))throw Error('wrong action');
        window.confirm=()=>false;
        await setup(b);
        if(el('notice').textContent)throw Error('cancel');
        window.confirm=()=>true;
        await setup(b);
        if(el('notice').textContent!=='MOCK')throw Error('helper');
        document.title='PASS-MISSING'
        """)
        with patch.object(env,'assist',return_value={'message':'MOCK'}) as start,patch.object(Path,'read_text',inject):
            dom=subprocess.check_output(flags+['--dump-dom',url],timeout=45).decode('utf8')
            state=re.search('<title>(.*?)</title>',dom)[1]
            if state!='PASS-MISSING':raise ValueError(state)
            start.assert_called_once_with()
        print(state,flush=True)
if __name__=='__main__':
    if '--browser' in sys.argv:browser()
    else:unittest.main(verbosity=2)
