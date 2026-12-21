"""Reconcile offline G1 evidence and build a self-contained local dashboard."""
import json,shutil,subprocess,tempfile,re
from pathlib import Path
from . import master_qc as qc,master_av as av,accept_master as qa,voiceflow as wf,roles, picture as pic
from .executor import check
ROOT=qc.ROOT
V=qa.WORK

TEST="""<script>
async function qaLocal(){
 try{
  const ok=(x,m)=>{if(!x)throw Error(m)};
  const v=el('video');
  for(const topic of ['Intermittent','Resilient']){
   el(topic).click();
   ok(el('title').textContent===topic&&el('rows').children.length===4,'switch');
   ok(v.paused&&v.muted,'audio');
   ok(el('metrics').textContent.includes(data[topic].items.find(x=>x.id==='master-level').detail.LUFS.toFixed(2)),'level');
   if(v.readyState<1)await new Promise(resolve=>v.onloadedmetadata=resolve);
   ok(v.videoWidth===1080&&v.videoHeight===1920&&v.duration===data[topic].duration,'metadata');
   const b=el('rows').querySelector('button');b.click();
   ok(Math.abs(v.currentTime-Number(b.textContent)/30)<.0334,'seek');
   ok(el('assets').children.length===(topic==='Resilient'?8:7),'rights');
  }
  document.title='PASS-OFFLINE'
 }catch(e){document.title='FAIL-'+e.message}
}
qaLocal()
</script>"""
def browser(path):
    flags=[Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),'--headless','--no-first-run','--mute-audio',
           '--disable-gpu','--disable-background-networking','--window-size=1540,1050','--force-device-scale-factor=0.8','--virtual-time-budget=11000']
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        flags+=['--user-data-dir='+td]
        with tempfile.NamedTemporaryFile('w',dir=ROOT,encoding='utf8',delete=False,suffix='.html') as fd:
            test=Path(fd.name)
            fd.write(path.read_text('utf8').replace('</body>',TEST+'</body>'))
        try:
            raw=subprocess.check_output(flags+['--dump-dom',test.as_uri()],timeout=45).decode('utf8')
            value=re.search('<title>(.*?)</title>',raw)[1]
            print(value,flush=True)
            check(value=='PASS-OFFLINE','浏览器未完成')
        finally:test.unlink(missing_ok=True)
        subprocess.run(flags+['--screenshot='+str(V/'dashboard.png'),path.as_uri()],check=True,timeout=45)
    return dict(result=value,hash=wf.digest(path),image=wf.digest(V/'dashboard.png'),
                checks=['two topics','local media metadata','muted','frame seeking','measurements','asset counts'])

def main():
    with wf.exclusive(ROOT):
        payload={};summary={}
        faults=wf.read(V/'faults.json')
        check(faults['before']==qa.protected() and faults['unchanged'],'受保护内容变化')
        for path in (pic.FF,pic.PROBE,Path(qc.__file__),Path(av.__file__),Path(qa.__file__)):
            check(faults['toolHashes'][path.name]==wf.digest(path),'工具版本不一致')
        for topic,expected in roles.PINS.items():
            folder=ROOT/topic
            doc=wf.read(folder/'report.json')
            ok=wf.read(V/(topic+'-faults.json'))
            check(doc['topic']==topic and doc['zipSHA256']==expected==ok['zip'],'错包')
            check(not doc['failures'] and doc['technical']=='pass-with-notes' and
                  set(doc['warnings'])=={'colour-tags','edge-graphics'},'需人工复核新诊断')
            check(set(doc['human'].values())=={'pending'} and doc['publicUse']=='blocked'
                  and doc['platformAuthorization']=='not-granted' and not doc['publishable'],'界限异常')
            check(len(ok['tests'])==9 and all(t['status']=='rejected' for t in ok['tests']) and
                  set(ok['combined'])=={'manifest','fcpxml','streams','wav/sfx','sum','master-level','safe-area'},'故障未拦截')
            rows={x['id']:x['detail'] for x in doc['items']}
            check(len(rows)==24 and len(rows['manifest']['files'])==18 and len(rows['safe-area'])==4,'检查缺失')
            check(all(x['scope']=='internal-preview' for x in rows['provenance']['assets']),'资产范围变化')
            check(len(rows['fcpxml']['linked'])==7 and rows['fcpxml']['resolveImport']=='pending','交接范围异常')
            check(all((folder/k).stat().st_size>0 for k in ['edges.jpg','captions.jpg']),'抽帧缺失')
            payload[topic]=doc
            summary[topic]=dict(zip=expected,report=wf.digest(folder/'report.json'),frames=rows['edges']['decodedFrames'],
                passed=sum(x['status']=='pass' for x in doc['items']),warnings=doc['warnings'],human=doc['human'],
                levels=rows['master-level'],internalAssets=len(rows['provenance']['assets']),standaloneRejected=9,
                combined=ok['combined'],publicUse='blocked',publishable=False)
        tests=(V/'regression.txt').read_text('utf-8-sig')
        retest=(V/'recheck.txt').read_text('utf-8-sig')
        check('Ran 166 tests' in tests and tests.strip().endswith('OK') and
            'Ran 15 tests' in retest and retest.strip().endswith('OK'),'测试不完整')
        html=(wf.HOME/'master.template.html').read_text('utf-8-sig').replace('__REPORTS__',wf.encode(payload).replace('<',r'\u003c'))
        page=ROOT/'Review.html'
        page.write_text(html,'utf8')
        ui=browser(page)
        check(faults['before']==qa.protected(),'保护项变化')
        wf.atomic(V/'final.json',dict(date='2026-12-15',topics=summary,tests=166,finalFocusedRecheck=15,
            browser=ui,originalsUnchanged=True,defaultSkillUnchanged=True,formalQueuesUnchanged=True,
            platformContact=False,externalCalls=0,costFen=0,publishable=False,resolveImport='not-run',
            evidence={f.relative_to(ROOT).as_posix():wf.digest(f) for f in sorted(ROOT.rglob('*'))
             if f.is_file() and f.name not in ['writer.lock','final.json']}))
        print('G1 verified',[(t,s['passed'],s['warnings']) for t,s in summary.items()])
if __name__=='__main__':main()
