"""Read anonymous local exports. Keep preferences separate from project defaults."""
from pathlib import Path
from collections import Counter
import argparse, uuid
from . import shelf, voiceflow as wf

def aggregate(suite,docs):
    pairs={x['id']:x for x in suite['pairs']}
    seen={}
    counts={k:Counter() for k in pairs}
    comments=[]
    for doc in docs:
        shelf.require(doc.get('format')==1 and doc['version']==suite['version'],'Wrong suite')
        key=str(uuid.UUID(doc['review']))
        if key in seen:
            shelf.require(seen[key]==wf.key(doc),'Conflicting exports from same session')
            continue
        seen[key]=wf.key(doc)
        require=shelf.require
        require(isinstance(doc['answers'],dict) and len(doc['answers'])>0,'Missing choices')
        require(len(doc['order'])==len(pairs) and all(type(x) is int and x in (0,1) for x in doc['order']),'Invalid assignment')
        for name,note in doc['answers'].items():
            require(name in pairs,'Invalid study')
            trial=pairs[name]
            side=doc['order'][list(pairs).index(name)]
            require(note['pair']==trial['hash'] and note['order']==side,'Media/order mismatch')
            require(type(note['frame']) is int and 0<=note['frame']<trial['frames'],'Bad frame')
            require(isinstance(note['reason'],str) and len(note['reason'])<=600,'Bad comment')
            choice=note['choice']
            require(choice in ('A','B','tie'),'Invalid choice')
            value='tie' if choice=='tie' else str(trial['variants'][side if choice=='A' else 1-side]['value'])
            counts[name][value]+=1
            if note['reason']:comments.append(dict(study=name,frame=note['frame'],reason=note['reason'],value=value))
    def winner(row):
        if not row:return None
        v,n=row.most_common(1)[0]
        return v if v!='tie' and n*2>sum(row.values()) else None
    motion=[winner(counts[k]) for k in ('sweep','lens')]
    return dict(version=suite['version'],sessions=len(seen),counts={k:dict(v) for k,v in counts.items()},
        comments=comments,motion_candidate=motion[0] if motion[0] and motion[0]==motion[1] else None,
        status='review-required' if seen else 'no-evidence',promoted=False)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('files',nargs='*',type=Path)
    ap.add_argument('--output',type=Path)
    a=ap.parse_args()
    result=aggregate(wf.read(shelf.ROOT/'index.json'),[wf.read(p) for p in a.files])
    if a.output:
        if a.output.exists():ap.error('Choose a new report path')
        wf.atomic(a.output,result)
    print(wf.encode(result))

