"""Verify two actual deliveries and restore the original under a single writer lock."""
from . import revision as rev, voiceflow as wf, review

def main():
    with wf.exclusive(rev.ROOT):
        r,old,_=rev.current()
        folder=rev.ROOT/'revisions/24b5a079c2ec9df0'
        data=wf.read(folder/'result.json')
        if old!=data['base']:raise ValueError('Not on test baseline')
        copy=rev.INDEX.read_bytes()
        review.publish(rev.ROOT)
        before=wf.digest(rev.ROOT/'Review.html')
        cand=data['candidate']
        other,_=rev.load_version(cand)
        rev.load_version(old)
        changes=[k for k,x in r['nodes'].items() if x['outputs']!=other['nodes'][k]['outputs']]
        if set(changes)!={'captions','motion','shot-1020','picture','delivery'}:raise ValueError(changes)
        try:
            rev.switch(cand)
            if rev.current()[1]!=cand or rev.sha(other) not in (rev.ROOT/'Review.html').read_text('utf8'):
                raise ValueError('Switch failed')
            try:rev.revise(wf.read(folder/'notes.json'),False)
            except ValueError as e:
                if 'different video' not in str(e):raise
            else:raise ValueError('Did not reject stale notes')
        finally:
            if rev.current()[1]!=old:rev.switch(old)
        if rev.INDEX.read_bytes()!=copy or before!=wf.digest(rev.ROOT/'Review.html'):
            wf.atomic(rev.INDEX,r)
            review.publish(rev.ROOT)
            raise ValueError('Roundtrip mismatch')
        record=dict(base=old,candidate=cand,changed=changes,reused_content=len(r['nodes'])-len(changes),
                    stale_rejected=True,restored=True,index=wf.digest(rev.INDEX),review=before)
        wf.atomic(folder/'verified.json',record)
        print(wf.encode(record))

if __name__=='__main__':main()
