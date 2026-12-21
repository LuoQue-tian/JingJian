"""Exercise the generated static page on loopback in a disposable, synthetic-only browser."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,re,tempfile,subprocess,threading
from . import roles as r,voiceflow as wf,accept_roles as qa,skill_gate as gate
from .executor import check

TEST="""<img hidden src="/wait"><script>
async function verify(){
 const sleep=n=>new Promise(ok=>setTimeout(ok,n));
 const assert=(x,reason)=>{if(!x)throw Error(reason)};
 async function ready(){
  for(let i=0;i<180;i++){
   if(v.readyState>=2&&!v.seeking&&Math.abs(v.currentTime-(frame+.25)/30)<.08&&frame>0){paint();return}
   await sleep(50)
  }
  throw Error('decode '+index+' '+v.readyState+' '+v.currentTime+' '+frame)
 }
 try{
  await ready();assert(v.muted&&v.paused&&v.videoWidth===1080,'silent');
  assert($('export').disabled&&!$('reveal').textContent,'hidden');
  if(!location.search){
   for(let i=0;i<pairs.length;i++){
    if(i)load(i);await ready();
    let left=$('a').getContext('2d').getImageData(0,0,540,960).data;
    let right=$('b').getContext('2d').getImageData(0,0,540,960).data;
    assert(left.some((x,i)=>i%4!==3&&x>100),'blank');
    assert(left.some((x,i)=>Math.abs(x-right[i])>15),'identical '+i);
    if(p.axis==='transition'){
     assert($('shot').textContent.includes('reveal'),'precut');
     $('next').click();await ready();
     assert($('shot').textContent.includes('roots'),'postcut')
    }
    $('fault').value='caption';$('fault').onchange();
    assert($('impact').textContent.startsWith('caption/'),'route');
    assert($('save').disabled,'early');
    v.playbackRate=2;await $('play').onclick();
    for(let j=0;j<150&&!session.watched[p.id];j++)await sleep(50);
    assert(session.watched[p.id],'not watched '+i);
    $('tie').click();$('reason').value='synthetic QA';$('reason').oninput();
    assert(!$('save').disabled,'cannot save');$('save').click()
   }
   assert(completed()&&!$('export').disabled&&$('reveal').textContent,'reveal');
   assert(ballot().origin==='synthetic','QA marker');
  }
  document.title='PASS-ROLES'
 }catch(e){document.title='FAIL-'+e.message}
 const probe=new Image();probe.src='/done/'+encodeURIComponent(document.title)
}
verify()
</script>"""
def main():
    suite=gate.suite()
    path=r.ROOT/'Review.html'
    html=path.read_text('utf8').replace("originType='browser-unverified'","originType='synthetic'").replace('</body>',TEST+'</body>')
    check("originType='synthetic'" in html,'test origin')
    done=threading.Event()
    allowed={'/studies/'+p['folder']+'/pair.mp4' for p in suite['pairs']}
    status=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def reply(self,b,content='text/html; charset=utf-8',code=200,extra=None):
            self.send_response(code)
            self.send_header('Content-Type',content)
            self.send_header('Content-Length',str(len(b)))
            for k,v in (extra or {}).items():self.send_header(k,v)
            self.end_headers()
            try:self.wfile.write(b)
            except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):pass
        def do_GET(self):
            url=self.path
            if url=='/wait':
                done.wait(64)
                return self.reply(b'','image/png')
            if url.startswith('/done/'):
                status.append(url[6:])
                done.set()
                return self.reply(b'','image/png')
            if url in ['/','/?view']:return self.reply(html.encode('utf8'))
            if url not in allowed:return self.reply(b'',code=404)
            buf=(r.ROOT/url[1:]).read_bytes()
            m=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
            if m:
                a,z=int(m[1]),int(m[2]) if m[2] else len(buf)-1
                return self.reply(buf[a:z+1],'video/mp4',206,{'Accept-Ranges':'bytes','Content-Range':f'bytes {a}-{z}/{len(buf)}'})
            self.reply(buf,'video/mp4')
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server,tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        url=f'http://127.0.0.1:{server.server_port}/'
        browser=Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
        flags=[browser,'--headless','--no-first-run','--disable-gpu','--disable-background-networking','--mute-audio',
             '--window-size=1520,1024','--force-device-scale-factor=0.8']
        try:
            dom=subprocess.check_output(flags+['--user-data-dir='+temp+'/qa','--dump-dom',url],timeout=80).decode('utf8')
            result=re.search('<title>(.*?)</title>',dom)[1]
            print(result,status,flush=True)
            check(result=='PASS-ROLES','browser failed')
            done.clear()
            image=qa.VERIFY/'screen.png'
            subprocess.run(flags+['--user-data-dir='+temp+'/still','--screenshot='+str(image),url+'?view'],check=True,timeout=72)
            check(status==['PASS-ROLES']*2,'screenshot unavailable')
            wf.atomic(qa.VERIFY/'browser.json',dict(status=result,source=wf.digest(path),image=wf.digest(image),
                suite=suite['version'],sessionsImported=0,syntheticOnly=True,checks=['8 pairs decoded','distinct pixels',
                'muted','cut frame mapping','caption route','full playback required','reveal after eight','export ready']))
        finally:server.shutdown();t.join()
if __name__=='__main__':main()
