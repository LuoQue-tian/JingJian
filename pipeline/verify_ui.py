"""Exercise the local UI in an isolated headless browser against the verification queue."""
import threading,tempfile,subprocess,shutil,re
from unittest.mock import patch
from pathlib import Path
from . import jobs, taskboard, voiceflow as wf

TEST="""<img hidden src="/qa-wait"><script>
async function verifyUI(){
 const assert=(x,m)=>{if(!x)throw Error(m)};
 async function pixels(){
   if(v.readyState<2||v.seeking||loading)await new Promise((resolve,reject)=>{
    function check(){if(v.readyState>=2&&!v.seeking&&!loading)resolve();else setTimeout(check,55)}check()});
   const c=document.createElement('canvas');c.width=90;c.height=160;
   const ctx=c.getContext('2d');ctx.drawImage(v,0,0,90,160);
   assert(v.videoWidth===1080&&ctx.getImageData(0,0,90,160).data.filter((x,i)=>i%4!==3&&x>124).length>600,'decoded image');
 }
 try{
 if(!base||loading||!sources){setTimeout(verifyUI,50);return}
 assert(v.paused&&v.muted,'silent');
 if(name!=='quiz'){ $('project').value='quiz'; $('project').onchange();setTimeout(verifyUI,100);return }
 if(!base||loading){setTimeout(verifyUI,50);return}
 await pixels();assert(focus===0&&shot===0,'cue');
 $('zh').value='透明的玻璃，能看清细节。';$('zh').oninput();
 $('grade').value='1.06';$('grade').oninput();$('music').value='-1.5';$('music').oninput();
 await $('plan').onclick();assert(plan&&Object.keys(plan.changes).length===3,'preview '+$('message').textContent);
 const id=plan.id;await $('submit').onclick();assert(tasks()[id].status==='ready','submit');
 const pick=[...$('jobs').querySelectorAll('button')].find(b=>b.textContent==='选用');
 assert(pick,'choose button'); await pick.onclick();assert(base===id,'switch');await pixels();
 await $('undo').onclick();assert(base==='original','undo');await pixels();
 assert(Object.keys(tasks()).length===1,'dedup');
 document.title='PASS-BOARD';
  }catch(err){document.title='FAIL-'+err.message}
 await fetch('/qa-done');
}
setTimeout(verifyUI,100)
</script>"""
def main():
    q=jobs.Queue(jobs.ROOT/'verification')
    template=wf.HOME/'taskboard.html'
    read=Path.read_text
    def inject(path,*a,**kw):
        html=read(path,*a,**kw)
        return html.replace('</html>',TEST+'</html>') if path==template else html
    browser=Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
    with taskboard.serve(q,0) as server, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        done=threading.Event()
        handler=server.RequestHandlerClass
        original=handler.do_GET
        def wait_page(self):
            if self.path=='/qa-done':done.set();return self.reply({})
            if self.path=='/qa-wait':
                done.wait(19)
                return self.reply({})
            return original(self)
        handler.do_GET=wait_page
        t=threading.Thread(target=server.serve_forever,daemon=True)
        t.start()
        flags=[browser,'--headless','--no-first-run','--disable-gpu','--disable-background-networking','--mute-audio',
               '--user-data-dir='+tmp,'--window-size=1440,970','--force-device-scale-factor=0.8']
        url='http://127.0.0.1:'+str(server.server_port)+'/'
        try:
            with patch.object(Path,'read_text',inject):
                text=subprocess.check_output(flags+['--dump-dom',url],timeout=40).decode('utf8')
                result=re.search(r'<title>(.*?)</title>',text)[1]
                print(result)
                jobs.check(result=='PASS-BOARD','Browser test failed')
                out=q.root/'board.png'
                done.clear()
                subprocess.run(flags+['--screenshot='+str(out),url],check=True,timeout=30)
                jobs.check(done.is_set(),'Page failed to load')
            wf.atomic(q.root/'browser.json',dict(status=result,checks=['decoded-original-and-candidate','muted','select','edit','diff','submit','dedup','activate','undo'],
                      template=wf.digest(template),image=wf.digest(out)))
        finally:
            server.shutdown();t.join()
            rec=q.view()['projects']['quiz']
            if rec['active']!='original':q.action('undo',dict(project='quiz',base=rec['active']))
if __name__=='__main__':main()

