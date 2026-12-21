"""G2 static review and consistency checks. No submission adapter."""
import json,re,subprocess,sys,tempfile
from pathlib import Path
from . import offline_draft as d,rehearsal as sim,accept_rehearsal as qa
from .offline_draft import require
V=qa.VERIFY
TEST="""<script>
(async()=>{
 try{
 for(const t of ['Intermittent','Resilient']){
  el(t).click();
  await el('cover').decode();
  if(el('cover').naturalWidth!==1080||el('cover').naturalHeight!==1920||
    el('title').textContent!==docs[t].doc.title||el('sha').textContent!==docs[t].doc.video.sha256||
    el('human').children.length!==6||el('technical').children.length!==2||
    el('files').children.length!==5||!el('files').firstChild.href.includes(docs[t].doc.id)||
    !el('edges').href.includes(t)||!el('cover').src.includes(docs[t].doc.id)||
    [...document.links].some(a=>a.protocol!=='file:')||document.forms.length)throw Error(t);
 }
 document.title='PASS-OFFLINE';
 }catch(e){document.title='FAIL '+e}
})();
</script>"""
def browser(path):
    flags=[Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),'--headless','--no-first-run','--mute-audio',
        '--disable-gpu','--disable-background-networking','--disable-sync','--disable-component-update',
        '--host-resolver-rules=MAP * ~NOTFOUND','--no-proxy-server','--window-size=1490,1250','--force-device-scale-factor=0.85','--virtual-time-budget=6500']
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        flags+=['--user-data-dir='+td]
        with tempfile.NamedTemporaryFile('w',dir=d.ROOT,encoding='utf8',delete=False,suffix='.html') as fd:
            test=Path(fd.name)
            fd.write(path.read_text('utf8').replace('</html>',TEST+'</html>'))
        try:
            raw=subprocess.check_output(flags+['--dump-dom',test.as_uri()],timeout=45).decode('utf8')
            value=re.search('<title>(.*?)</title>',raw)[1]
            require(value=='PASS-OFFLINE','浏览器检查未完成 '+value)
        finally:test.unlink(missing_ok=True)
        subprocess.run(flags+['--screenshot='+str(V/'dashboard.png'),path.as_uri()],check=True,timeout=45)
    return dict(result=value,checks=['both topics','SVG decode 1080x1920','video hash','draft links','6 pending','2 warnings','local links','no forms'])
def main():
    ledger=sim.Ledger()
    cases=json.loads((V/'simulation.json').read_bytes())
    raw=(V/'tests.txt').read_bytes()
    tests=raw.decode('utf-16' if raw.startswith(b'\xff\xfe') else 'utf-8-sig')
    require('Ran 20 tests in ' in tests and tests.strip().endswith('OK'),'G2 测试记录有误')
    require(cases['externalCalls']==cases['charges']==0 and cases['realReceipt'] is None and
            cases['publishable'] is False and cases['authorization']=='not-granted','模拟边界不符')
    history={};data={};topics={};paths=[]
    for topic in d.TOPICS:
        ident=ledger.head(topic)
        row=ledger.current(ident)
        trace=ledger.trace(ident)
        doc=row['draft'];case=cases['cases'][topic]
        require(cases['unchangedG1'][topic]==doc['source'] and case['isolated'] and
                row['simulation']==sim.payload(doc) and trace['effects']==1,'G1 或本机记录变化')
        require(case['retry']['version']==ident and case['retry']['effects']==1 and
                sum(x['event']=='reused' for x in case['retry']['events'])==case['concurrentRepeats']==12 and
                any(x['event']=='failed' for x in case['retry']['events']) and
                len(case['denied'])==11 and all(case['denied'].values()),'并发或故障证据不符')
        for stage in ('uncommitted','committed'):
            v=case[stage]
            require(v['exit']==73 and v['before']['effects']==int(stage=='committed') and
                    v['after']['effects']==1 and v['after']['version']==ident,'中断恢复不符')
        require(case['versions']['old']['version']==ident!=case['versions']['new']['version'] and
                all(x['effects']==1 for x in case['versions'].values()),'错版测试不符')
        history[topic]=dict(trace=trace,simulation=row['simulation'])
        data[topic]=dict(doc=doc,qa=dict(denied=len(case['denied']),repeats=case['concurrentRepeats']))
        topics[topic]=dict(id=ident,videoReference=doc['video'],G1=doc['source'],gates=doc['gates'],
            simulatedOperation=trace['operation'],effects=1,blockedCases=len(case['denied']),
            concurrentRepeats=case['concurrentRepeats'],recovered=['uncommitted','committed','transient'])
        paths.extend((ledger.snap/ident).iterdir())
    path=d.ROOT/'Review.html'
    template=(d.HERE/'rehearsal.template.html').read_text('utf-8-sig')
    d.atomic(path,template.replace('__DRAFTS__',d.encode(data).replace('<',r'\u003c')).encode('utf8'))
    d.atomic(V/'history.json',d.dump(history))
    result=browser(path)
    paths.extend([path,V/'dashboard.png',V/'history.json',V/'tests.txt',V/'simulation.json'])
    for t in d.TOPICS:require(ledger.current(ledger.head(t))['draft']==data[t]['doc'],'草稿已更新')
    final=dict(format='G2-offline-evidence-v1',topics=topics,tests=20,browser=result,source='G1-only',
        verifiedSRT=4,realReceipt=None,authorization='not-granted',charges=0,externalCalls=0,publishable=False,
        stoppedBeforeG3=True,evidence={p.relative_to(d.ROOT).as_posix():d.sha(p.read_bytes()) for p in paths},
        code={f:d.sha((d.HERE/f).read_bytes()) for f in ('offline_draft.py','rehearsal.py','accept_rehearsal.py',
                'test_rehearsal.py','report_rehearsal.py','rehearsal.template.html')})
    d.atomic(V/'final.json',d.dump(final))
    print(result,len(paths),'evidence files')
if __name__=='__main__':
    sys.addaudithook(qa.no_network)
    main()
