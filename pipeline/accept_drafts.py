"""Real two-candidate acceptance. Never write the production queue."""
import time,subprocess
import numpy as np
from . import drafts, jobs, voiceflow as wf, picture as pic
from .jobs import check

def main():
    home=drafts.ROOT/'verification'
    q=drafts.Queue(home)
    original=wf.digest(jobs.ROOT/'queue.json')
    src=q.sources['quiz']
    files=[src.get('video') for src in q.sources.values()]
    hashes=list(map(wf.digest,files))
    ids=[]
    q.start()
    try:
        for title,slots in [('玻璃对照',{}),('振翅入镜',{'visual/pair':'character.moth@1','fx/pair':'sfx.wing@1'})]:
            row=q.action('create',dict(project='quiz',base='original',title=title))
            edits={'zh/pair-1':'透过玻璃，细节清晰可见。'}
            versions={v:drafts.catalog()[v]['version'] for v in slots.values()}
            d=dict(project='quiz',draft=row['id'],rev=1)
            q.action('save',dict(d,edits=edits,slots=slots,versions=versions))
            d.update(rev=2)
            plan=q.action('plan',d)
            key=plan['id']
            d['plan']=key
            for _ in range(2):check(q.action('submit',d)['id']==key,'dedup')
            ids.append(key)
            end=time.time()+240
            while time.time()<end and q.view()['tasks'][key]['status'] in ('queued','running'):time.sleep(.25)
            job=q.view()['tasks'][key]
            print(key,job['status'],job['error'],flush=True)
            check(job['status']=='ready','render')
    finally:q.close()
    q=drafts.Queue(home)
    check(q.action('plan',d)==plan,'reload')
    check(len(set(ids))==2 and 'part.wing@1' in plan['config']['_lock'],'dependency')
    q.action('switch',dict(project='quiz',base='original',id=key))
    q.action('undo',dict(project='quiz',base=key))
    def decode(k,args):
        return subprocess.check_output([pic.FF,'-v','error','-ss','0.5','-i',q.artifact('quiz',k,'mp4'),*args,'pipe:1'])
    def diff(args,dtype):
        a,b=[np.frombuffer(decode(k,args),dtype).astype(float) for k in ids]
        return float(np.mean(abs(a-b)))
    delta=diff(['-frames:v','1','-vf','crop=210:150:840:90','-pix_fmt','rgb24','-f','rawvideo'],'uint8')
    sound=diff(['-t','0.15','-vn','-f','s16le'],'<i2')
    print(delta,sound,flush=True)
    check(delta>1 and sound>0,'missing visual/audio change')
    check(hashes==list(map(wf.digest,files)) and original==wf.digest(jobs.ROOT/'queue.json'),'original drift')
    wf.atomic(home/'accept.json',dict(ids=ids,plan=plan,reopen=True,dedup=True,undo=q.view()['projects']['quiz']['active'],
        originalHashes=hashes,formalQueue=original,meanPixelDelta=delta,meanAudioDelta=sound,
        outputs=[q.task(k,'quiz')['result'] for k in ids]))
if __name__=='__main__':main()
