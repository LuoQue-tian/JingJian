"""Field fixture only. Compare the preserved 0.5 export with the new Windows export."""
from pathlib import Path
import hashlib
import json
import sys
import numpy as np
from pipeline import cut_media as media, review_render, voiceflow as wf

ROOT = Path(__file__).resolve().parent
REPORT = ROOT/'docs/video-agent'
MARKS = [599,600,720,743,744,745,780,810,838,839,840,841]


def inspect(path):
    sha = review_render.verify(path,1050)
    frame_hashes = media.run('ffmpeg','-v','error','-xerror','-i',path,'-an',
                             '-f','framehash','-hash','sha256','pipe:1').stdout.splitlines()
    hashes = [line.split(b',')[-1] for line in frame_hashes if not line.startswith(b'#')]
    assert len(hashes)==1050
    raw = media.run('ffmpeg','-v','error','-ss','19','-i',path,'-frames:v','300',
                    '-vf','extractplanes=y','-f','rawvideo','pipe:1').stdout
    y = np.frombuffer(raw,np.uint8).reshape(300,360,640)
    # Follow the horizontal rule, avoiding the changing timecode in the image centre.
    band = y[:,:55,75:565].mean(axis=2)
    assert band.max(axis=1).min()>130
    line = band.argmax(axis=1)
    changes = np.abs(np.diff(y.astype(np.int16),axis=0)).mean(axis=(1,2))
    audio = media.run('ffmpeg','-v','error','-i',path,'-vn','-f','s16le','pipe:1').stdout
    def window(first,last):
        return changes[first-571:last-571]
    return hashes,dict(sha=sha,pcm=hashlib.sha256(audio).hexdigest(),
        headerY={n:int(line[n-570]) for n in MARKS},
        deltaY={n:round(float(changes[n-571]),4) for n in MARKS},
        maxHeaderStep=int(np.abs(np.diff(line)).max()),
        maxDeltaY=round(float(window(600,841).max()),4))


def compare(old,new,out):
    # Labels and timing reference are outside both full-size pictures.
    font = r"drawtext=fontfile='C\:/Windows/Fonts/segoeuib.ttf':fontsize=20"
    graph = ('[0:v][1:v]hstack,pad=1280:464:0:52:color=0x101820,'
             f"{font}:text='B   /   0.5      ORIGINAL':fontcolor=0xffd683:x=28:y=13,"
             f"{font}:text='B   /   0.6      SMOOTH RETURN':fontcolor=0x9ce6cc:x=668:y=13,"
             f"{font}:text='FRAME  %{{n}}    /    30 fps':fontcolor=white:x=28:y=427,"
             f"{font}:text='24.800 s    RETURN      /      28.000 s    JOIN    (840)':fontcolor=white:x=668:y=427,"
             "drawbox=x=0:y=412:w=iw:h=4:color=0x9ce6cc:t=fill:enable='between(n,744,839)',"
             "drawbox=x=0:y=412:w=iw:h=4:color=0xffd683:t=fill:enable='between(n,840,869)'[out]")
    media.run('ffmpeg','-v','error','-nostdin','-n','-i',old,'-i',new,
              '-filter_complex',graph,'-map','[out]','-map','1:a','-c:a','copy',
              '-c:v','libx264','-threads','5','-preset','veryfast','-crf','14',
              '-movflags','+faststart',out)
    sha = review_render.verify(out,1050)
    pcm = media.run('ffmpeg','-v','error','-i',out,'-vn','-f','s16le','pipe:1').stdout
    return dict(sha=sha,pcm=hashlib.sha256(pcm).hexdigest())


def main(replay,folder,out):
    original = wf.read(REPORT/'v05/Field.json')
    old = ROOT.parent/'agent-v05'
    saved = wf.read(REPORT/'v06/before.json')['before']
    assert all(media.digest(old/key)==sha for key,sha in saved.items())
    assert media.digest(ROOT/'rc/demo/Field.mp4')==saved['rc/demo/Field.mp4']
    for side in 'AB':
        assert media.digest(replay/f'Field-{side}.mp4')==original['sha'][side]
    assert media.digest(folder/'Field-A.mp4')==original['sha']['A']
    notes = wf.read(folder/'session.json')['B']['notes']
    assert notes==original['notes']
    paths = [old/'bench/studio'/original['folder']/'Field-B.mp4',folder/'Field-B.mp4']
    a,b = map(inspect,paths)
    changed = [i for i,(x,y) in enumerate(zip(a[0],b[0],strict=True)) if x!=y]
    assert changed and min(changed)>=600 and max(changed)<840
    assert a[1]['maxHeaderStep']>=10 and b[1]['maxHeaderStep']<=1
    assert b[1]['headerY'][743]<b[1]['headerY'][840]-10
    assert b[1]['deltaY'][840]<a[1]['deltaY'][840]/3
    paired = compare(*paths,out)
    assert paired['pcm']==a[1]['pcm']==b[1]['pcm']==original['pcm']
    print(json.dumps(dict(replay=replay.name,folder=folder.name,verifiedOriginalFiles=len(saved),
                          firstChanged=changed[0],lastChanged=changed[-1],changed=len(changed),
                          identicalOutside=1050-240,old=a[1],new=b[1],comparison=paired),indent=2))


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
