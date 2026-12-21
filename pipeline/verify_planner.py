"""End-to-end planning, integrity and silent browser checks in a separate store."""
from unittest.mock import patch
from pathlib import Path
import tempfile,threading,subprocess,re
from http.client import HTTPConnection
from . import planner as pl,planning,voiceflow as wf
from .jobs import check

TEST="""<img hidden src="/qa-wait"><script nonce="__TOKEN__">
async function test(){
 function assert(x,s){if(!x)throw Error(s+' '+$('message').textContent)}
 try{
 if(!brief||busy){setTimeout(test,60);return}
 assert(plan&&plan.nodes.length===31,'plan');
 await $('save').onclick();const id=prior;assert(id,'save');
 $('example').value='1';$('example').onchange();
 await run('preview');assert(plan&&plan.id!==id,'second');
 await run('save');assert(state.saved.includes(id)&&state.saved.includes(plan.id),'both');
 $('saved').value=id;await run('open');assert(plan.id===id,'restore');
 $('duration').value=1;$('duration').oninput();await run('preview');
 assert(!plan&&$('save').disabled&&$('message').textContent.includes('不一致'),'duration');
 $('duration').value=24;$('duration').oninput();
 $('tabs').children[1].click();
 $('direction').value+=' 小幅上移';$('direction').oninput();
 await run('preview');assert(diff&&diff.affected.length===5&&diff.same.length===26,'diff');
 document.querySelector('[data-key="motion/reveal"]').click();
 assert($('graph').querySelectorAll('.dep').length===2,'deps');
 assert($('lock').textContent.includes('part.wing@1'),'lock');
 document.title='PASS-PLANNER'
 }catch(e){document.title='FAIL-'+e.message}
 await fetch('/qa-done?'+document.title)
}
setTimeout(test,100)
</script>"""
def main():
    home=pl.ROOT/'verification'
    q=pl.Plans(home/'snapshots')
    home.mkdir(exist_ok=True,parents=True)
    receipts=[]
    for b in pl.examples():
        plan=pl.compile_plan(b)
        key=plan['id']
        check(plan==pl.compile_plan(b)==q.save(b,key)==pl.Plans(q.root).reopen(key),'unstable')
        b['shots'][1]['direction']+=' 小幅上移'
        delta=pl.change(plan,pl.compile_plan(b))
        check(len(delta['affected'])==5 and len(delta['same'])==26,'dependency spill')
        receipts.append(dict(id=key,topic=b['topic'],tasks=len(plan['nodes']),diff=delta,
                             snapshot='snapshots/'+key+'.json',externalCalls=plan['externalCalls']))
    template=wf.HOME/'planning.html'
    read=Path.read_text
    def inject(path,*args,**kw):
        s=read(path,*args,**kw)
        return s.replace('</body>',TEST+'</body>') if path==template else s
    browser=Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
    with planning.serve(q,0) as server,tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        done=threading.Event()
        handler=server.RequestHandlerClass
        original=handler.do_GET
        def wait_page(self):
            if self.path.startswith('/qa-done?'):
                print(self.path[:200]);done.set() if self.path.endswith('PASS-PLANNER') else None;return self.reply({})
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
            conn=HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            conn.request('POST','/api/save',body='{}')
            check(conn.getresponse().status==403,'untrusted save')
            conn.close()
            with patch.object(Path,'read_text',inject):
                text=subprocess.check_output(flags+['--dump-dom',url],timeout=40).decode('utf8')
                result=re.search(r'<title>(.*?)</title>',text)[1]
                print(result)
                check(result=='PASS-PLANNER','Browser test failed')
                out=home/'board.png'
                done.clear()
                subprocess.run(flags+['--screenshot='+str(out),url],check=True,timeout=30)
                check(done.is_set(),'Page failed to load')
            wf.atomic(home/'browser.json',dict(status=result,checks=['preview','save','second-topic','reopen','timing-blocked','affected-only','dependencies','lock','untrusted-save-rejected'],
                      template=wf.digest(template),image=wf.digest(out),plans=receipts))
        finally:
            server.shutdown();t.join()
if __name__=='__main__':main()
