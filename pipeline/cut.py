"""Project compiler. Half-open frame intervals and 48 kHz integer offsets."""
import argparse, bisect, copy, json, re
from fractions import Fraction
from pathlib import Path
from . import voiceflow as wf, review

class Conflict(ValueError):
    def __init__(self,code,**fields):
        self.report=dict(status="conflict",code=code,**fields)
        super().__init__(wf.encode(self.report))

def require(condition,code,**fields):
    if not condition:raise Conflict(code,**fields)

def ident(value):
    require(isinstance(value,str) and re.fullmatch('[a-z][a-z0-9_-]{0,39}',value),'bad_id',value=value)
    return value

def number(x):
    return type(x) is int and x>=0

def compile_project(p):
    require(p['format']==1 and p['rate']==48000 and p['shots'],'unsupported_project')
    num,den=p['fps']
    require(number(num) and number(den) and num*den>0,'bad_fps')
    spf=Fraction(48000*den,num)
    sample=lambda f:round(f*spf)
    project=ident(p['id'])
    tracks=[]; seen=set(); names=set(); cues=[]; fx=[]; start=0
    for s in p['shots']:
        k=ident(s['id'])
        require(k not in seen,'duplicate_shot',shot=k)
        seen.add(k)
        length=s['frames']
        require(number(length) and length>0,'bad_duration',shot=k)
        end=start+length
        if 'lock_start' in s:
            require(start==s['lock_start'],'locked_start',shot=k,expected=s['lock_start'],actual=start)
        fade=s.get('dissolve',0) if start else 0
        require(number(fade) and fade<length and (not fade or
            fade<=tracks[-1]['frames']-tracks[-1]['dissolve']),'transition_handles',shot=k)
        scene=copy.deepcopy(s['scene'])
        visual=wf.key([scene,length,p['fps']])
        key=wf.key([visual,fade,tracks[-1]['visual'] if fade else None])
        tracks.append(dict(id=k,start=start,end=end,frames=length,scene=scene,visual=visual,key=key,dissolve=fade,
                           sample=sample(start),stop=sample(end)))
        for c in s.get('cues',[]):
            cid=ident(c['id'])
            require(cid not in names,'duplicate_cue',cue=cid)
            names.add(cid)
            off=c['offset']
            require(number(off) and off<sample(end)-sample(start),'cue_outside',cue=cid)
            at=sample(start)+off
            require(not cues or at>cues[-1]['at'],'cue_order',cue=cid)
            require(all(isinstance(c[x],str) and c[x].strip() for x in ('en','zh','ipa')),'empty_line',cue=cid)
            cues.append(dict(c,shot=k,at=at))
        for e in s.get('events',[]):
            require(number(e['offset']) and e['offset']<sample(end)-sample(start),'event_outside',shot=k)
            fx.append(dict(kind=e['kind'],sample=sample(start)+e['offset']))
        start=end
    if 'locked_end' in p:
        require(p['locked_end']==start,'locked_end',expected=p['locked_end'],actual=start,delta_frames=start-p['locked_end'])
    for i,c in enumerate(cues):
        c['until']=cues[i+1]['at'] if i+1<len(cues) else sample(start)
    edits={}
    for label,cuts in p.get('edits',{}).items():
        require(len(cuts)>=2 and cuts[0]==0 and cuts[-1]==start and all(number(x) for x in cuts)
                and all(a<b for a,b in zip(cuts,cuts[1:])),'invalid_cut_list',track=label)
        clips=[]
        for i,(a,b) in enumerate(zip(cuts,cuts[1:])):
            media=p.get('overrides',{}).get(label,{}).get(str(i+1))
            layers=[dict(shot=s['id'],start=max(a,s['start']),end=min(b,s['end'])) for s in tracks if s['start']<b and s['end']>a]
            clips.append(dict(clip=i+1,start=a,end=b,source=media or 'program',source_start=0 if media else a,coverage=layers))
        edits[label]=clips
    return dict(id=project,fps=p['fps'],rate=48000,frames=start,samples=sample(start),shots=tracks,cues=cues,
                events=sorted(fx,key=lambda e:e['sample']),edits=edits,version=wf.key(p))

def locate(t,frame):
    require(number(frame) and frame<t['frames'],'bad_frame',frame=frame)
    shot=next(s for s in t['shots'] if s['start']<=frame<s['end'])
    return dict(shot=shot['id'],offset=frame-shot['start'],version=t['version'])

def relink(old,new,anchor):
    require(anchor['version']==old['version'] and old['id']==new['id'],'stale_note')
    def get(t):
        s=next((s for s in t['shots'] if s['id']==anchor['shot']),None)
        require(s is not None,'shot_removed',shot=anchor['shot'])
        require(number(anchor['offset']) and anchor['offset']<s['frames'],'note_trimmed')
        return s
    a,b=get(old),get(new)
    return dict(frame=b['start']+anchor['offset'],review=a['key']!=b['key'],version=new['version'])

def diff(old,new):
    def changed(field,signature):
        a={x['id']:signature(x) for x in old[field]}
        b={x['id']:signature(x) for x in new[field]}
        return sorted(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k))
    return dict(picture=changed('shots',lambda s:s['key']),moved=changed('shots',lambda s:s['start']),
        speech=changed('cues',lambda c:[c['en'],c['ipa'],c['speed']]),
        subtitles=changed('cues',lambda c:[c['at'],c['en'],c['zh'],c['until']]),
        event_timing=old['events']!=new['events'])

def speech_rows(t):
    return [[c['at']/48000,c['en'],c['zh'],c['ipa'],c['speed']] for c in t['cues']]

def resolve_spect():
    # Inspect the known edit description as data. Never execute Lua or import the GUI.
    fine=wf.FINE
    script=(fine/'resolve/P2_Spect_75.lua').read_text('utf-8-sig')
    cuts=list(map(int,re.search(r'local cuts=\{([\d,]+)\}',script)[1].split(',')))
    idx,val=map(int,re.search(r'if edited then cuts\[(\d+)\]=(\d+)',script).groups())
    edited=cuts.copy()
    edited[idx-1]=val
    bounds=list(map(int,re.search(r'^sections=\[([\d,]+)\]',(fine/'director.py').read_text('utf-8-sig'),re.M)[1].split(',')))
    seed=wf.read(wf.HOME/'seed.json')
    p=dict(format=1,id='spect',rate=48000,fps=[30,1],locked_end=2250,shots=[],
           edits=dict(clean=cuts,fine=edited),overrides={'fine':{str(idx):'Ribbon26.mp4'}})
    for a,b in zip(bounds,bounds[1:]):
        filename=f'{a:04d}.mp4'
        p['shots'].append(dict(id=f'spect-{a:04d}',frames=b-a,scene=dict(style='clip',file=filename,
                          sha256=seed[filename]),cues=[]))
    for i,(at,en,zh,ipa,speed) in enumerate(wf.read(fine/'story.json')):
        pos=round(at*48000)
        j=bisect.bisect_right(bounds,pos//1600)-1
        p['shots'][j]['cues'].append(dict(id=f'line-{i+1:02d}',offset=pos-bounds[j]*1600,en=en,zh=zh,ipa=ipa,speed=speed))
    return p

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('project',type=Path)
    ap.add_argument('--compare',type=Path)
    ap.add_argument('--output',type=Path)
    a=ap.parse_args()
    try:
        t=compile_project(wf.read(a.project))
        if a.output:wf.atomic(a.output,t)
        info=dict(project=t['id'],frames=t['frames'],samples=t['samples'],shots=len(t['shots']),cues=len(t['cues']))
        if a.compare:info['diff']=diff(compile_project(wf.read(a.compare)),t)
        print(wf.encode(info))
    except Conflict as exc:
        print(wf.encode(exc.report));return 2
if __name__=='__main__':raise SystemExit(main())
