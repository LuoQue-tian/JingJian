"""Run offline regression variants in the shared cache without publishing them."""
from .studio import ROOT,Build,run,wf
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

def main():
    proof={}
    def check(label,expected,**kw):
        opt=dict(provider='kokoro',story=wf.FINE/'story.json',music_db=0.,sfx_db=0.,grade=[],max_new=0,until='delivery')
        opt.update(kw)
        build=Build(ROOT)
        rep=run(build,Namespace(**opt))
        built=[k for k,node in build.nodes.items() if not node['hit']]
        allowed=set(expected)
        if rep['new_takes'] or set(built)-allowed:
            raise RuntimeError(f'Unexpected work {label} {built}')
        proof[label]=dict(built=built,reused=len(build.nodes)-len(built),new_takes=rep['new_takes'],
                          hashes={k:v['outputs'] for k,v in build.nodes.items()})
        print(label,built,proof[label]['reused'],flush=True)
        return set(k for k,v in proof[label]['hashes'].items() if v!=proof['baseline']['hashes'][k])
    with wf.exclusive(ROOT), TemporaryDirectory() as tmp:
        check('baseline',[])
        other=wf.read(wf.FINE/'story.json')
        other[0][2]='等一等，落下了什么？'
        alt=Path(tmp)/'story.json'
        wf.atomic(alt,other)
        for label,target,opts in [
            ('subtitle',['captions'],dict(story=alt,until='motion')),
            ('shot',['shot-1020','motion'],dict(grade=['1020=1.12'],until='motion')),
            ('music',['mix','delivery'],dict(music_db=-1.5)),
            ('zira',['captions','mix'],dict(provider='sapi',until='motion')),
            ('restore',[],{})]:
            changed=check(label,target,**opts)
            if changed!=set(target):raise RuntimeError(f'{label} changed {changed}')
            proof[label]['changed']=sorted(changed)
        wf.atomic(ROOT/'regression.json',proof)
        build=Build(ROOT)
        build.current='regression'
        build.event('complete',index='regression.json')
if __name__=='__main__':main()

