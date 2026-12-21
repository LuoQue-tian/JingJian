"""Inspect a pair exported by check_dialogue_review. No model or network."""
from pathlib import Path
import json
import hashlib
import subprocess
import sys

from pipeline import studio_session as studio,voiceflow as wf


def inspect(path):
    def decode(*options):
        return subprocess.check_output(['ffmpeg','-v','error','-xerror','-i',str(path),*options,'-'])
    v,a,_=studio.media.probe(path)
    assert (v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']))==(1920,1080,'30/1',540)
    assert (a['codec_name'],int(a['sample_rate']),a['channels'])==('aac',48000,2)
    pcm=decode('-map','0:a:0','-f','s16le')
    frames=[s.split(',')[-1].strip() for s in decode('-map','0:v:0','-f','framemd5').decode().splitlines()
            if s and not s.startswith('#')]
    assert len(frames)==540
    return hashlib.sha256(pcm).hexdigest(),frames


def audit(folder):
    session=studio.Session.open(folder)
    paths=[folder/('Story-'+label+'.mp4') for label in 'AB']
    for label,path in zip('AB',paths):
        assert session.data[label]['sha']==wf.digest(path)
    a,left=inspect(paths[0])
    b,right=inspect(paths[1])
    assert a==b
    changed={i for i in range(540) if left[i]!=right[i]}
    notes=session.data['B']['notes']
    spans=[(n['start'],n['end']) for n in notes]
    inside=set()
    for start,end in spans:
        assert changed.intersection(range(start,end))
        inside.update(range(start,end))
    return dict(session=folder.name,planner=session.data['B']['planner'],spans=spans,
                sha256=[wf.digest(p) for p in paths],decoded_pcm=a,changed=len(changed),
                outside=sorted(changed-inside),unchangedOutside=540-len(inside|changed))


if __name__=='__main__':
    for name in sys.argv[1:]:
        print(json.dumps(audit(studio.ROOT/name)),flush=True)
