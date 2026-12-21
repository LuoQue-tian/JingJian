"""D3 offline review changes. Only CLI switch/undo updates the review index."""
import argparse, copy, math, re, os, tempfile
from pathlib import Path
from . import studio, review, voiceflow as wf

ROOT=studio.ROOT
INDEX=ROOT/'latest-delivery.json'
VERS=ROOT/'versions'

def sha(r):
    return r['nodes']['delivery']['outputs']['Spect.mp4']

def media(root,r):
    p=(root/r['nodes']['delivery']['path']/'Spect.mp4').resolve()
    if not p.is_relative_to(root.resolve()) or wf.digest(p)!=sha(r):
        raise ValueError('Video changed or outside project')
    return p

def recipe(r,story):
    if wf.key(story)!=r['story']:raise ValueError('Source story changed')
    return dict(story=story,provider=r['provider'],music_db=r['music_db'],sfx_db=r['sfx_db'],
                grades={str(k):v for k,v in r['grades'].items()})

def make_plan(r,story,lines,doc):
    if doc.get('sha256')!=sha(r) or doc.get('fps')!=30:
        raise ValueError('Review belongs to a different video or frame rate')
    notes=doc.get('notes')
    if not isinstance(notes,list) or not 1<=len(notes)<=500:raise ValueError('Expected 1 to 500 notes')
    before=recipe(r,story)
    cfg=copy.deepcopy(before)
    starts=sorted(int(k[5:]) for k in r['nodes'] if k.startswith('shot-'))
    changes={}
    manual=[]
    for n in notes:
        f=n['frame']
        if type(f)!=int or not 0<=f<2250:raise ValueError('Invalid frame')
        shot=max(a for a in starts if a<=f)
        line=max([1]+[i for i,start,end,s in lines if start*30<=f*1000])
        if n.get('shotStart')!=shot or n.get('line')!=line:raise ValueError('Position mismatch')
        text=n['text'].strip()
        m=re.fullmatch(r'(中文|饱和度|配乐|音效)\s*[:：=]\s*(.+)',text)
        if not m:
            manual.append(n)
            continue
        kind,v=m.groups()
        if kind=='中文':
            i,a,b,old=lines[line-1]
            if not a*30<=f*1000<b*30 or old!=story[line-1][2]:
                raise ValueError('Position must be inside the original subtitle')
            if re.search(r'[\\{}\r\n]',v) or not v.strip():raise ValueError('Unsafe subtitle')
            key='zh-'+str(i)
            cfg['story'][line-1][2]=v
            hit=['captions','picture','delivery']
        else:
            m=re.fullmatch(r'([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(dB)?',v,re.I)
            if not m:raise ValueError('Expected numeric target')
            v=float(m[1])
            if kind=='饱和度':
                if m[2] or not 0<=v<=2:raise ValueError('Saturation range 0..2')
                key='shot-'+str(shot)
                old=before['grades'].get(str(shot),1)
                cfg['grades'][str(shot)]=v
                hit=[key,'motion','picture','delivery']
            else:
                if not -24<=v<=6:raise ValueError('Gain range -24..6 dB')
                key={'配乐':'music_db','音效':'sfx_db'}[kind]
                old=before[key]
                cfg[key]=v
                hit=['mix','delivery']
        if key in changes and changes[key]['after']!=v:raise ValueError('Conflicting notes for '+key)
        changes[key]=dict(frame=f,kind=kind,before=old,after=v,affected=hit)
    changes={k:x for k,x in changes.items() if x['before']!=x['after']}
    return dict(base=sha(r),config=cfg,changes=changes,manual=manual,
                affected=sorted({k for x in changes.values() for k in x['affected']}))

def version(r,story):
    cfg=recipe(r,story)
    data=dict(config=cfg,video=sha(r),nodes={k:v['outputs'] for k,v in r['nodes'].items()})
    return wf.key(data)[:20]

def snapshot(r,story):
    key=version(r,story)
    VERS.mkdir(parents=True,exist_ok=True)
    path=VERS/(key+'.json')
    if not path.exists():wf.atomic(path,dict(result=r,story=story))
    return key

def load_version(key):
    if not re.fullmatch('[0-9a-f]{20}',key):raise ValueError('Invalid version ID')
    data=wf.read(VERS/(key+'.json'))
    r,story=data['result'],data['story']
    if version(r,story)!=key:raise ValueError('Modified snapshot')
    for node in r['nodes'].values():
        for name,h in node['outputs'].items():
            path=(ROOT/node['path']/name).resolve()
            if not path.is_relative_to(ROOT.resolve()) or wf.digest(path)!=h:
                raise ValueError('Invalid version artifact')
    return r,story

def current():
    r=wf.read(INDEX)
    media(ROOT,r)
    story=wf.read(wf.FINE/'story.json')
    if r['story']!=wf.key(story):
        story=wf.read(ROOT/'stories'/(r['story']+'.json'))
    return r,snapshot(r,story),story

def switch(key):
    old,previous,_=current()
    r,story=load_version(key)
    if key==previous:return dict(active=key)
    (ROOT/'stories').mkdir(exist_ok=True)
    wf.atomic(ROOT/'stories'/(r['story']+'.json'),story)
    wf.atomic(VERS/'switch.json',dict(previous=previous,active=key))
    wf.atomic(INDEX,r)
    try:review.publish(ROOT)
    except Exception:
        wf.atomic(INDEX,old)
        raise
    return dict(active=key,previous=previous)

def compare(folder,base,candidate,left,right,plan):
    data=dict(left='../../'+media(ROOT,left).relative_to(ROOT).as_posix(),
              right='../../'+media(ROOT,right).relative_to(ROOT).as_posix(),
              base=base,candidate=candidate,changes=plan['changes'])
    html=(wf.HOME/'compare.template.html').read_text('utf-8-sig')
    (folder/'Compare.html').write_text(html.replace('__DATA__',wf.encode(data).replace('<',r'\u003c')),'utf8')

def revise(doc,execute):
    r,base,story=current()
    path=ROOT/r['nodes']['captions']['path']/'Chinese.srt'
    if wf.digest(path)!=r['nodes']['captions']['outputs']['Chinese.srt']:raise ValueError('Damaged timing')
    plan=make_plan(r,story,list(review.rows(path)),doc)
    folder=ROOT/'revisions'/wf.key([base,doc])[:16]
    folder.mkdir(parents=True,exist_ok=True)
    wf.atomic(folder/'notes.json',doc)
    wf.atomic(folder/'plan.json',plan)
    result=dict(base=base,folder=str(folder),changes=plan['changes'],manual=len(plan['manual']),
                status='blocked' if plan['manual'] else 'planned' if plan['changes'] else 'unchanged')
    if not execute or result['status']!='planned':return result
    cfg=plan['config']
    story=cfg['story']
    wf.atomic(folder/'story.json',story)
    args=argparse.Namespace(story=folder/'story.json',max_new=0,until='delivery',
              provider=cfg['provider'],music_db=cfg['music_db'],sfx_db=cfg['sfx_db'],
              grade=[f'{a}={v}' for a,v in cfg['grades'].items()])
    build=studio.Build(ROOT)
    try:
        alt=studio.run(build,args)
        changed=[k for k,node in alt['nodes'].items() if node['outputs']!=r['nodes'][k]['outputs']]
        if set(changed)-set(plan['affected']):raise ValueError('Unexpected output drift '+str(changed))
        candidate=snapshot(alt,story)
        compare(folder,base,candidate,r,alt,plan)
        result.update(candidate=candidate,status='ready',changed=changed,new_takes=alt['new_takes'],
                      built=[k for k,v in alt['nodes'].items() if not v['hit']])
        wf.atomic(folder/'result.json',result)
        build.event('candidate',version=candidate)
        return result
    except Exception as exc:
        build.event('failed',error=type(exc).__name__,message=str(exc)[:200])
        raise

def main():
    parser=argparse.ArgumentParser()
    cmd=parser.add_subparsers(dest='action',required=True)
    for name in ('plan','build'):cmd.add_parser(name).add_argument('notes',type=Path)
    cmd.add_parser('switch').add_argument('version')
    cmd.add_parser('undo')
    cmd.add_parser('status')
    a=parser.parse_args()
    with wf.exclusive(ROOT):
        if a.action=='status':out=dict(active=current()[1])
        elif a.action=='switch':out=switch(a.version)
        elif a.action=='undo':
            rec=wf.read(VERS/'switch.json')
            if current()[1]!=rec['active']:raise ValueError('Current version changed')
            out=switch(rec['previous'])
        else:out=revise(wf.read(a.notes),a.action=='build')
    print(wf.encode(out))
    if out.get('status')=='blocked':raise SystemExit(2)
if __name__=='__main__':main()
