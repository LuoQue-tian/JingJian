"""Exercise the local UI in an isolated headless browser against the verification queue."""
import threading,tempfile,subprocess,shutil,re
from unittest.mock import patch
from pathlib import Path
from . import jobs, drafts, desk, voiceflow as wf

TEST="""<img hidden src="/qa-wait"><script>
async function verifyUI(){
 const check=(x,msg)=>{if(!x)throw Error(msg+' '+$('alert').textContent)};
 const until=async fn=>{for(let i=0;i<150;i++){if(fn())return;await new Promise(r=>setTimeout(r,70))}throw Error('timeout '+$('alert').textContent)};
 try{
 await until(()=>shot);
 const prior=localStorage.getItem('qa');
 if(prior)check(row?.id===prior&&row.edits['zh/pair-1']==='透过玻璃，细节清晰可见。'&&row.lock['part.wing@1'],'restore');
 $('project').value='lantern';await $('project').onchange();
 $('right').value='quiz/original';choose(sources.lantern.shots[2]);check(!$('missing').hidden,'missing');
 choose(sources.lantern.shots[1]);$('offset').value=88;seek();
 check($('frameA').textContent.includes('244')&&$('frameB').textContent.includes('448'),'remap');
 const cut=sources.quiz.shots[2];cut.end-=100;seek();check($('warn').textContent.includes('末帧'),'crop');cut.end+=100;
 $('project').value='quiz';await $('project').onchange();
 $('title').value='剪辑复核';await $('create').onclick();
 $('zh').value='透过玻璃，细节清晰可见。';$('zh').oninput();
 $('visual').value='character.moth@1';$('visual').onchange();
 $('fx').value='sfx.wing@1';$('fx').onchange();
 await until(()=>!dirty&&row.rev>1);
 check(row.lock['part.wing@1']&&Object.keys(row.lock).length===3,'lock');
 localStorage.qa=row.id;
 await $('plan').onclick();check(plan&&Object.keys(plan.changes).length===3,'diff');
 await $('submit').onclick();check(data.tasks[plan.id]?.status==='ready','submit');
 const btn=[...$('jobs').querySelectorAll('button')].find(b=>b.textContent==='选用');
 await btn.onclick();check(active()===plan.id&&row.base==='original','branch');
 await $('undo').onclick();check(active()==='original','undo');
 $('left').value='quiz/'+tasks().find(t=>t.title==='玻璃对照').id;
 $('right').value='quiz/'+plan.id;seek();
 await until(()=>['a','b'].every(id=>$(id).readyState>=2&&!$(id).seeking&&Math.abs($(id).currentTime-(34.35/30))<.02));
 const pixels=['a','b'].map(id=>{
  const v=$(id);check(v.paused&&v.muted&&v.videoWidth===1080,'muted decoded');
  const c=document.createElement('canvas');c.width=210;c.height=150;
  const g=c.getContext('2d');g.drawImage(v,840,90,210,150,0,0,210,150);return g.getImageData(0,0,210,150).data;
 });
 check(pixels[0].filter((x,i)=>Math.abs(x-pixels[1][i])>20).length>500,'different pixels');
 document.title='PASS-DRAFTS';
 }catch(e){document.title='FAIL-'+e.message}
 await fetch('/qa-done?'+document.title);
}
setTimeout(verifyUI,100)
</script>"""
def main():
    q=drafts.Queue(drafts.ROOT/'verification')
    template=wf.HOME/'desk.html'
    read=Path.read_text
    def inject(path,*a,**kw):
        html=read(path,*a,**kw)
        return html.replace('</html>',TEST+'</html>') if path==template else html
    browser=Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
    with desk.serve(q,0) as server, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        done=threading.Event()
        handler=server.RequestHandlerClass
        original=handler.do_GET
        def wait_page(self):
            if self.path.startswith('/qa-done?'):
                print(self.path[:200]);done.set() if self.path.endswith('PASS-DRAFTS') else None;return self.reply({})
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
                jobs.check(result=='PASS-DRAFTS','Browser test failed')
                out=q.root/'board.png'
                done.clear()
                subprocess.run(flags+['--screenshot='+str(out),url],check=True,timeout=30)
                jobs.check(done.is_set(),'Page failed to load')
            wf.atomic(q.root/'browser.json',dict(status=result,checks=['two-decoded-candidates','pixel-difference','muted','draft-create','autosave','browser-reopen','dependency-lock','diff','submit','dedup','activate','undo','missing','244-to-448','simulated-crop'],
                      template=wf.digest(template),image=wf.digest(out)))
        finally:
            server.shutdown();t.join()
            rec=q.view()['projects']['quiz']
            if rec['active']!='original':q.action('undo',dict(project='quiz',base=rec['active']))
if __name__=='__main__':main()
