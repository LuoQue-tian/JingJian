"""Local review-page and continuity QA. Never submit ratings or change originals."""
from pathlib import Path
import re,tempfile,subprocess,threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from . import viewer_cut as vc,offline_draft as d,voiceflow as wf,master_av as av
from .offline_draft import require
import numpy as np
TEST="""<script>
(async()=>{
 try{
 const settled=()=>new Promise((resolve,reject)=>{v.addEventListener('seeked',resolve,{once:true});v.addEventListener('error',()=>reject(Error('media '+v.error.message)),{once:true})});
 for(const [id,t,dur] of [['r','Resilient',24],['i','Intermittent',22]]){
   document.title='loading '+t;const ready=settled();el(id).click();await ready;
   if(v.duration!==dur)throw Error('duration');
   if(topic!==t||!v.paused)throw Error('load');
   const jump=settled();el('times').children[2].click();await jump;
   if(Math.abs(v.currentTime-data[t][2][2][0])>.05)throw Error('seek');
   const stamp=v.currentTime;
   for(const k of ['old','fresh']){
      document.title='check '+t+' '+k;const swapped=settled();el(k).click();await swapped;
      if(Math.abs(v.currentTime-stamp)>.06)throw Error('swap time '+v.currentTime);
      if(!v.paused||!v.currentSrc.endsWith(t+(k==='old'?'-internal.mp4':'-v2.mp4')))throw Error('wrong asset')
   }
 }
 document.title='PASS-COMPARE'
 }catch(e){document.title='FAIL '+e}
 new Image().src="__BARRIER__/done"
})();
</script><img src="__BARRIER__/hold">"""
def browser(page):
    done=threading.Event()
    class Gate(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            if self.path=='/done':done.set()
            if self.path=='/hold':done.wait(16)
            self.send_response(204);self.end_headers()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td,ThreadingHTTPServer(('127.0.0.1',0),Gate) as srv:
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        local='http://127.0.0.1:'+str(srv.server_port)
        with tempfile.NamedTemporaryFile('w',dir=page.parent,suffix='.html',encoding='utf8',delete=False) as fp:
            fp.write(page.read_text('utf-8-sig').replace('media-src', 'img-src '+local+'; media-src').replace('</body>',TEST.replace('__BARRIER__',local)+'</body>'));test=Path(fp.name)
        try:
            flags=[Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),'--headless','--disable-gpu','--no-first-run','--disable-background-networking','--disable-sync','--mute-audio','--user-data-dir='+td]
            raw=subprocess.check_output(flags+['--dump-dom',test.as_uri()],timeout=50).decode('utf8')
            result=re.search('<title>(.*?)</title>',raw)[1]
            require(result=='PASS-COMPARE',result)
            return result
        finally:done.set();srv.shutdown();test.unlink(missing_ok=True)
def continuity(p):
    raw=av.ff(p.parent,'-i',p,'-vf','scale=180:320:flags=area,format=gray','-f','rawvideo','pipe:1').stdout
    pixels=np.frombuffer(raw,'uint8').reshape(720,320,180)[:,:230].astype('float32')
    delta=np.abs(np.diff(pixels,axis=0)).mean(axis=(1,2))
    return dict(meanLumaDeltaAtCut={str(k):round(float(delta[k-1]),3) for k in (150,330,540)},
        maxLumaDeltaFirstSixSeconds=round(float(delta[:179].max()),3),maxFrameFirstSixSeconds=int(delta[:179].argmax()+1))
def main():
    page=d.HERE.parents[1]/'点我看新版.html'
    browserResult=browser(page);print(browserResult,flush=True)
    data={};durations=[]
    for t in d.TOPICS:
        folder=vc.ROOT/t
        meta=wf.read(folder/'check.json')
        prev=wf.read(vc.DEST/t/'check.json')
        require(all(wf.digest(folder/f)==h for f,h in meta['files'].items()),'候选附件变化')
        old=vc.DEST/t/prev['video']
        require(wf.digest(old)==meta['previous']==prev['sha256'] and not meta['publishable'],'原版本变化')
        require(meta['aac']==prev['aacHash'] and meta['peakBottom']==0,'音频或页脚变化')
        data[t]=dict(video=meta['sha256'],prior=meta['previous'],check=wf.digest(folder/'check.json'))
        if t=='Resilient':
            data[t].update(oldLuma=continuity(old),newLuma=continuity(folder/meta['video']))
        durations.extend(meta['durations'])
    gains=[x['newMs']-x['oldMs'] for x in durations]
    from .spring_scene import flight
    pts=np.array([flight(n/30)[:2] for n in range(720)])
    speed=np.linalg.norm(np.diff(pts,axis=0),axis=1)
    require(speed.max()<18 and pts[:,1].min()>260,'航迹突跳或越界')
    resp=dict(maxFlightPxPerFrame=float(speed.max()),peakFlightFrame=int(speed.argmax()+1),topics=data,browser=browserResult,reviewPage=wf.digest(page),totalCues=len(gains),minGainMs=min(gains),
        maxGainMs=max(gains),meanGainMs=sum(gains)/len(gains),feedback=wf.digest(vc.ROOT/'feedback/evidence.json'),
        scripts={n:wf.digest(d.HERE/n) for n in ('spring_scene.py','viewer_cut.py','verify_viewer_cut.py')},
        publicUse='blocked',humanReview='pending',changedDefault=False)
    d.atomic(vc.ROOT/'verification.json',d.dump(resp))
    print(data['Resilient']['oldLuma'],data['Resilient']['newLuma'],resp['meanGainMs'])
if __name__=='__main__':main()
