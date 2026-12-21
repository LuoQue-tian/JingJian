"""Small offline speech workflow. Run as python -B -m pipeline.voiceflow from P2."""
import argparse, contextlib, hashlib, json, os, sys, time, wave, tempfile, math
from pathlib import Path
import numpy as np
from .tools import speech

HOME=Path(__file__).resolve().parent
FINE=HOME.parent/'production/fine'
RATE=48000

def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def encode(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False)
def key(x): return hashlib.sha256(encode(x).encode()).hexdigest()
def read(path):return json.loads(path.read_text('utf-8-sig'))

@contextlib.contextmanager
def exclusive(root):
    # Windows releases the byte-range lock on process exit, including a crash.
    import msvcrt
    root.mkdir(exist_ok=True,parents=True)
    with (root/'writer.lock').open('a+b') as f:
        if f.tell()==0: f.write(b'1');f.flush()
        f.seek(0)
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as e:raise RuntimeError('Another build holds the cache lock') from e
        try:yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def atomic(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf8',delete=False) as f:
        f.write(encode(data)+'\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path)

def engine(provider):
    version=dict(code=digest(Path(speech.__file__)),provider=provider,python=sys.version.split()[0],numpy=np.__version__)
    if provider=='kokoro':
        base=Path(os.getenv('SPECT_MODELS',speech.DEFAULT_MODEL_DIR))
        version['files']={name:digest(base/name) for name in ['kokoro-v1.0.int8.onnx','voices-v1.0.bin','kokoro_onnx/config.json']}
    elif provider=='sapi':
        version.update(voice='Microsoft Zira',os=str(sys.getwindowsversion().build))
    else:raise ValueError('Only offline voices are enabled')
    return version

def make_plan(story,provider,seconds):
    if not story or seconds<=0 or not math.isfinite(seconds):raise ValueError('Invalid duration')
    v=engine(provider)
    rows=[]
    for i,(t,text,zh,ipa,speed) in enumerate(story):
        stop=story[i+1][0] if i+1<len(story) else seconds
        if not (0<=t<stop<=seconds and round(t*RATE)<round(stop*RATE)):raise ValueError('Invalid time window')
        if not text.strip() or not (0.5<=speed<=2) or (provider=='kokoro' and not ipa.strip()):raise ValueError('Invalid speech request')
        request=dict(provider=provider,text=text,speed=speed)
        if provider=='kokoro':request['ipa']=ipa
        rows.append(dict(id=i+1,start=round(t*RATE),end=round(stop*RATE),request=request,key=key([v,request])))
    return dict(rows=rows,version=v,duration_samples=round(seconds*RATE),cost=0,workflow=digest(Path(__file__)))

def valid(cache,k):
    path=cache/(k+'.wav')
    try:
        meta=read(cache/(k+'.json'))
        if meta['key']!=k or digest(path)!=meta['sha256']:return False
        with wave.open(str(path)) as w:
            return (w.getsampwidth(),w.getframerate(),w.getnchannels(),w.getnframes())==(2,RATE,1,meta['duration_samples'])
    except (OSError,ValueError,TypeError,KeyError,wave.Error,EOFError):return False

def preview(plan,root):
    keys={row['key'] for row in plan['rows']}
    need=sum(not valid(root/'cache',k) for k in keys)
    return dict(job=key(plan),cost=plan['cost'],lines=len(plan['rows']),unique=len(keys),new_takes=need)

def execute(plan,root,max_new=None,budget=0):
    if not math.isfinite(budget) or plan['cost']>budget or plan['cost']!=0:raise ValueError('Cost limit')
    with exclusive(root):
        quote=preview(plan,root)
        cache=root/'cache'
        dest=root/'jobs'/quote['job']
        dest.mkdir(exist_ok=True,parents=True)
        cache.mkdir(exist_ok=True)
        atomic(dest/'plan.json',plan)
        def event(kind,**data):
            item=dict(at=time.time(),event=kind,**data)
            with (dest/'events.jsonl').open('a',encoding='utf8') as log:log.write(encode(item)+'\n')
            atomic(dest/'state.json',item)
        if max_new is not None and quote['new_takes']>max_new:
            event('paused',reason='take limit',**quote)
            raise ValueError('Take limit exceeded before synthesis')
        event('running',**quote)
        calls=0
        seen=set()
        try:
            result=np.zeros(plan['duration_samples'],dtype='<i2')
            over=[]
            cues=[]
            for row in plan['rows']:
                k=row['key']
                path=cache/(k+'.wav')
                if k not in seen and not valid(cache,k):
                    meta=speech.synthesize(row['request'],path)
                    calls+=1
                    if meta['cost']!=0 or digest(path)!=meta['sha256']:raise ValueError('Invalid provider result')
                    atomic(cache/(k+'.json'),dict(meta,key=k))
                    if not valid(cache,k):raise ValueError('Invalid WAV')
                    status='created'
                else:status='reused'
                seen.add(k)
                event(status,id=row['id'],key=k)
                with wave.open(str(path)) as f:pcm=np.frombuffer(f.readframes(f.getnframes()),'<i2')
                # SAPI pads even very short words with ~0.8 s of silence.
                # Preserve the cached take; keep safety margins on the spoken edges.
                if row['request']['provider']=='sapi':
                    active=np.flatnonzero(np.abs(pcm.astype(np.int32))>20)
                    if active.size==0:raise ValueError('Silent SAPI take')
                    pcm=pcm[max(0,int(active[0])-1920):int(active[-1])+6240]
                a,b=row['start'],row['end']
                if len(pcm)>b-a:
                    over.append(dict(id=row['id'],extra_samples=len(pcm)-(b-a)))
                else:result[a:a+len(pcm)]=pcm
                cues.append(dict(id=row['id'],key=k,start=a,stop=a+len(pcm),slot_end=b))
            atomic(dest/'cues.json',cues)
            if over:
                event('retime',conflicts=over)
                return dict(quote,status='retime',calls=calls,conflicts=over)
            path=dest/'voice.wav'
            with wave.open(str(dest/'partial.wav'),'wb') as w:
                w.setparams((1,2,RATE,len(result),'NONE','NONE'));w.writeframes(result.tobytes())
            os.replace(dest/'partial.wav',path)
            rep=dict(quote,status='verified',calls=calls,sha256=digest(path),samples=len(result))
            atomic(dest/'receipt.json',rep)
            event('verified',**rep)
            return rep
        except Exception as e:
            event('failed',error=type(e).__name__,calls=calls)
            raise

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['plan','execute'])
    ap.add_argument('--story',type=Path,default=FINE/'story.json')
    ap.add_argument('--provider',choices=['sapi','kokoro'],default='kokoro')
    ap.add_argument('--seconds',type=float,default=75)
    ap.add_argument('--max-new',type=int)
    ap.add_argument('--root',type=Path,default=HOME/'work')
    ap.add_argument('--speed',action='append',default=[],metavar='LINE=RATE')
    a=ap.parse_args()
    story=read(a.story)
    for override in a.speed:
        number,rate=override.split('=',1)
        if not 1<=int(number)<=len(story):ap.error('Invalid line number')
        story[int(number)-1][4]=float(rate)
    plan=make_plan(story,a.provider,a.seconds)
    rep=preview(plan,a.root) if a.action=='plan' else execute(plan,a.root,a.max_new)
    print(encode(rep))
    return 2 if rep.get('status')=='retime' else 0
if __name__=='__main__':sys.exit(main())
