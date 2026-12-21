"""Regression on real media; all changes use in-memory copies."""
import copy, wave
from pathlib import Path
import numpy as np
from . import voiceflow as wf, episode, cut, picture

def require(x,message):
    if not x:raise RuntimeError(message)

def check():
    root=picture.ROOT
    master=wf.read(wf.HOME/'lantern.json')
    base=cut.compile_project(master)
    result={}
    for name in ('lantern','quiz','spect'):
        old=wf.read(root/(name+'-latest.json'))
        t=picture.project(name)
        rep=episode.make(t)
        require(rep['sha256']==old['sha256'] and not rep['new_takes'],'Not repeatable')
        require(all(x['hit'] for x in rep['nodes'].values()),'Cache miss')
        a=Path(rep['stems'])
        def read(k):
            with wave.open(str(a/(k+'.wav'))) as w:
                require(w.getnframes()==t['samples'] and w.getframerate()==48000 and w.getnchannels()==2,'audio format')
                return np.frombuffer(w.readframes(w.getnframes()),'<i2').astype('int32')
        mix=read('master')
        require(np.array_equal(mix,read('voice')+read('music')+read('sfx')),'Stem mismatch')
        result[name]=dict(frames=rep['frames'],lines=rep['lines'],shots=rep['shots'],edit_tracks=rep['edits'],
                       repeat_hits=len(rep['nodes']),sha256=rep['sha256'],exact_pcm_sum=True)
    other=copy.deepcopy(master)
    other['shots'][0]['cues'][0].update(en='Do you see the moth?',ipa='du ju sˈiː ðə mˈɔːθ?')
    alt=cut.compile_project(other)
    diff=cut.diff(base,alt)
    require(diff['speech']==['moon-1'] and not diff['picture'],'Unexpected speech scope')
    plan=wf.make_plan(cut.speech_rows(alt),'kokoro',alt['samples']/48000)
    take=wf.execute(plan,wf.HOME/'work',1)
    require(take['status']=='verified' and take['calls']<=1,'Incorrect retake')
    result['line_change']=dict(diff=diff,matching_other_lines=10,extra_calls=take['calls'],job=take['job'])
    other=copy.deepcopy(master)
    other['shots'][0]['cues'][1]['offset']=24000
    short=cut.compile_project(other)
    over=wf.execute(wf.make_plan(cut.speech_rows(short),'kokoro',short['samples']/48000),wf.HOME/'work',0)
    require(over['status']=='retime' and over['calls']==0,'Truncation')
    result['overflow']=over['conflicts']
    other=copy.deepcopy(master)
    other['locked_end']=base['frames']
    other['shots'][1]['frames']+=15
    try:cut.compile_project(other)
    except cut.Conflict as e:
        require(e.report['code']=='locked_end' and e.report['delta_frames']==15,'Missed lock')
        result['end_lock']=e.report
    else:raise RuntimeError('Expected end lock')
    other=copy.deepcopy(master)
    other['shots'].insert(1,dict(id='insert',frames=45,scene=dict(style='nocturne',mode='moon',title='Moon')))
    longer=cut.compile_project(other)
    record=cut.relink(base,longer,cut.locate(base,244))
    require(record['frame']==289 and not record['review'],'Bad relink')
    result['insert']=dict(diff=cut.diff(base,longer),anchor=record)
    other=copy.deepcopy(master)
    other['shots'][1]['scene']['title']='New pane'
    d=cut.diff(base,cut.compile_project(other))
    require(d['picture']==['veil','word'],'Missing dissolve handles')
    result['transition']=d
    path=root/'acceptance.json'
    if path.exists():
        old=wf.read(path).get('line_change',{})
        if old.get('job')==take['job']:result['line_change']['first_run_calls']=old.get('first_run_calls',old['extra_calls'])
    wf.atomic(path,result)
    print(wf.encode(result['line_change']))
if __name__=='__main__':
    with wf.exclusive(picture.ROOT):check()

