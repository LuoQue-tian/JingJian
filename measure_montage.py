"""Read back the exported Track demo pair. Keep encoding differences visible."""
import argparse
import hashlib
from pathlib import Path
import numpy as np
from pipeline import cut_media as media, studio_session as studio


def verify(folder):
    session = studio.Session.open(folder)
    d = session.data
    assert d['origin']['method']=='script-subtitle-keywords'
    assert d['frames']==576 and d['origin']['missing']==[]
    media.verify(session.project.sources[0])
    # The decoy with "白线" occupies [16,24) in the out-of-order input.
    assert not any(r['a']<720 and r['b']>480 for r in session.project.rows)
    assert [(n['start'],n['end']) for n in d['B']['notes']]==[(0,84),(279,429)]

    def read(side,*args):
        return media.run('ffmpeg','-v','error','-xerror','-i',folder/f'Track-{side}.mp4',*args,'-').stdout

    images,pcm = [],[]
    for side in 'AB':
        path = folder/f'Track-{side}.mp4'
        v,a,_ = media.probe(path)
        assert media.digest(path)==d[side]['sha']
        assert (v['width'],v['height'],int(v['nb_frames']),v['avg_frame_rate'])==(1280,720,576,'30/1')
        assert a['codec_name']=='aac' and int(a['sample_rate'])==48000
        audio = read(side,'-vn','-f','s16le')
        pcm.append(hashlib.sha256(audio).hexdigest())
        checks = read(side,'-an','-f','framemd5').decode().splitlines()
        frames = [l.split(',')[-1] for l in checks if l and not l.startswith('#')]
        assert len(frames)==576
        images.append(frames)
        print(side,d[side]['sha'],pcm[-1])
    assert pcm[0]==pcm[1]
    diff = [a!=b for a,b in zip(*images)]
    for a,b in [(0,84),(84,264),(264,279),(279,429),(429,468),(468,576)]:
        print(f'[{a},{b}) changed',sum(diff[a:b]))
    assert not any(diff[84:279]+diff[468:])
    assert any(diff[:84]) and any(diff[279:429])

    def tail(side):
        raw = read(side,'-ss','14.300','-frames:v','39','-pix_fmt','yuv420p','-f','rawvideo')
        return np.frombuffer(raw,np.uint8).reshape(39,1080,1280)[:,:720].astype('int16')
    delta = np.abs(tail('A')-tail('B'))
    print('Unedited tail Y mean absolute difference, max',float(delta.mean()),int(delta.max()))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    verify(parser.parse_args().folder)
