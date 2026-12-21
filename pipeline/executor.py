"""F2 local snapshot executor. One writer per isolated workspace."""
import argparse, json, os, re, shutil, tempfile, time, uuid
from pathlib import Path
from . import planner as pl, voiceflow as wf, picture as pic, shelf, episode, film_audio, film_art, film_tools

ROOT=wf.HOME/'run-work'
FIXTURES=pl.ROOT/'verification'/'snapshots'
# Frozen independent allowlist. No strings from a request are executed.
NAMES={'brief':'brief.validate','script':'script.check','voice':'voiceflow.kokoro','score':'local.score',
       'caption':'episode.subtitles','board':'storyboard.layout','motion':'local.motion','fx':'local.accent',
       'mix':'local.mix','subtitles':'episode.subtitles','assembly':'ffmpeg.mux','review':'local.review','handoff':'resolve.package'}
ORIGINAL={'Resilient':'7736011ec011a676eae801be9148dd68e25499079e2205daf753bb95d0affa81',
          'Intermittent':'59240ed2e28dea85ee7c269884bfe2aa03f4ecade819d7a8bc0dd2a5e9f72125'}
def check(ok,reason):
    if not ok:raise ValueError(reason)

def preflight(plan):
    check(plan['ready'] and plan['externalCalls']==0 and plan['estimatedFen']==0 and
          plan['priceSource']=='local-only-v1' and plan['brief']['budgetFen']>=0,'只允许零费用离线任务')
    b=plan['brief']
    check(b['scope']=='internal-preview' and b['target']=='local-review','未授权目标')
    check(b['topic'] in ORIGINAL,'该选题尚无本机动效与发音适配器')
    ref=pl.Plans(FIXTURES).read(ORIGINAL[b['topic']])
    check(plan['lock']==ref['lock'],'验收素材版本不一致')
    check(b['music']==ref['brief']['music'] and len(b['shots'])==4,'配乐或镜头尚未适配')
    for s,r in zip(b['shots'],ref['brief']['shots'],strict=True):
        check(all(s[k]==r[k] for k in ('id','seconds','en','asset','fx')),'台词、时长或素材尚未适配')
        check(s['direction'] in (r['direction'],r['direction']+' 小幅上移'),'未适配的构图指令')
        check(not re.search(r'[{}\\]',s['zh']),'无效字幕字符')
    check(all(n['kind'] in NAMES and NAMES[n['kind']]==n['tool'] for n in plan['nodes']),'未接入的工具')
    check(pl.order(plan['nodes'])==plan['nodes'],'节点依赖异常')
    return shelf.resolve(plan['lock'])

def engines():
    base=wf.key([wf.digest(Path(__file__)),wf.digest(Path(film_tools.__file__)),wf.digest(Path(wf.__file__))])
    audio=wf.digest(Path(film_audio.__file__))
    fonts=[wf.digest(Path('C:/Windows/Fonts')/f) for f in pic.art.FILES]
    mux=[wf.digest(pic.FF),wf.digest(pic.PROBE),wf.digest(Path(pic.__file__))]
    art=[wf.digest(Path(film_art.__file__)),wf.digest(Path(pic.art.__file__)),fonts]
    titles=[wf.digest(Path(episode.__file__)),wf.digest(Path(episode.titles.__file__)),fonts]
    return {k:wf.key([base,t, audio if k in ('voice','score','fx','mix') else None,
        mux if k in ('motion','assembly','review','handoff') else None,
        art if k in ('board','motion') else None,titles if k in ('subtitles','caption') else None]) for k,t in NAMES.items()}

def inventory(folder):
    result={}
    for p in sorted(folder.rglob('*')):
        if p==folder/'receipt.json' or p.is_dir():continue
        check(p.is_file() and p.stat().st_size and p.resolve().is_relative_to(folder.resolve()),'无效产物')
        result[p.relative_to(folder).as_posix()]=wf.digest(p)
    check(result,'没有实际产物')
    return result

def verified(folder,key):
    try:
        rec=wf.read(folder/'receipt.json')
        return rec['key']==key and rec['files']==inventory(folder)
    except (OSError,ValueError,KeyError,TypeError):return False

def materialize(root,key,node,engine,build):
    path=root/'cache'/key
    path.mkdir(parents=True,exist_ok=True)
    for dest in sorted(path.glob('v-*'),reverse=True):
        if verified(dest,key):return dest,'hit'
    old=any(path.glob('v-*'))
    with tempfile.TemporaryDirectory(dir=path) as work:
        tmp=Path(work)/'out';tmp.mkdir()
        build(tmp)
        files=inventory(tmp)
        wf.atomic(tmp/'receipt.json',dict(key=key,node=node['id'],input=node['key'],tool=node['tool'],engine=engine,files=files))
        dest=path/('v-'+uuid.uuid4().hex[:12])
        tmp.rename(dest)
    return dest,'repaired' if old else 'built'

def run(store,key,root=ROOT,stop_after=None):
    plan=store.reopen(key)
    paths=preflight(plan)
    versions=engines()
    root=Path(root)
    with wf.exclusive(root):
        job=root/'runs'/key
        job.mkdir(parents=True,exist_ok=True)
        wf.atomic(job/'snapshot.json',plan)
        attempt=uuid.uuid4().hex
        results={};keys={};rows=[]
        def record(status,**extra):
            data=dict(status=status,plan=key,attempt=attempt,nodes=rows,**extra)
            wf.atomic(job/'state.json',data)
            with (job/'events.jsonl').open('a',encoding='utf8') as f:
                f.write(wf.encode(dict(at=time.time(),attempt=attempt,status=status,count=len(rows),**extra))+'\n')
            return data
        for node in plan['nodes']:
            name=node['id']
            version=versions[node['kind']]
            task=wf.key([name,node['key'],version,[keys[d] for d in node['deps']]])
            record('running',current=name)
            try:
                deps={d:results[d] for d in node['deps']}
                out,status=materialize(root,task,node,version,lambda tmp:
                     film_tools.build(tmp,node,plan,deps,paths))
            except Exception as exc:
                record('failed',current=name,error=str(exc)[:500],recovery=node['recovery'])
                raise
            results[name]=out;keys[name]=task
            rows.append(dict(id=name,key=task,status=status,path=out.relative_to(root).as_posix()))
            print(name,status,flush=True)
            if stop_after==len(rows):return record('paused',current=name)
        complete=record('ready',package=rows[-1]['path'])
        wf.atomic(job/'ready.json',complete)
        return complete

def activate(root,key):
    check(re.fullmatch('[a-f0-9]{64}',key),'无效版本')
    with wf.exclusive(root):
        job=root/'runs'/key
        rec=wf.read(job/'ready.json')
        snap=wf.read(job/'snapshot.json')
        check(rec['plan']==key==snap['id'] and rec['status']=='ready','不完整的候选')
        target=(root/rec['package']).resolve()
        check(target.is_relative_to((root/'cache').resolve()) and verified(target,rec['nodes'][-1]['key']),'候选异常')
        topic=snap['brief']['topic']
        check(topic in ORIGINAL,'项目异常')
        wf.atomic(root/(topic+'.json'),dict(plan=key,package=rec['package']))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('snapshot',help='F1 saved plan id or sample title')
    ap.add_argument('--verification',action='store_true')
    ap.add_argument('--pause',type=int)
    args=ap.parse_args()
    root=ROOT/'verification' if args.verification else ROOT
    store=pl.Plans(FIXTURES if args.snapshot in ORIGINAL else pl.ROOT)
    result=run(store,ORIGINAL.get(args.snapshot,args.snapshot),root,args.pause)
    print(result['status'],root/result.get('package',''))
if __name__=='__main__':main()
