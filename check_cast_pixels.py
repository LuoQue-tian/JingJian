"""Independent A/B check on every decoded frame of the costume change."""
from tempfile import TemporaryDirectory
from pathlib import Path
import shutil
import numpy as np
from check_flight import OUT, ROOT, ct, wf, sb


def sample(folder, start, end):
    raw = ct.av.ff(folder,'-i',folder/'Welcome.mp4','-vf',
                   f'trim=start_frame={start}:end_frame={end},scale=720:1280:flags=lanczos:in_color_matrix=bt709,'
                   'crop=280:460:220:110,format=rgb24','-fps_mode','passthrough','-f','rawvideo','pipe:1').stdout
    return np.frombuffer(raw,'uint8').reshape(end-start,460,280,3)


def reject(movie, record, shot):
    state = wf.read(OUT/(record+'.json'))['state']
    plan = wf.read(ROOT/'runs'/state['run']/'plan.json')
    with TemporaryDirectory(dir=ROOT) as temp:
        temp = Path(temp)
        shutil.copyfile(movie,temp/(record+'.mp4'))
        try:
            ct.inspect(temp,plan,sb.ag.ex.shelf.resolve(plan['lock']))
        except ValueError as exc:
            assert shot in str(exc),str(exc)
            assert not (temp/'continuity.json').exists()
            return str(exc)
    raise AssertionError('Accepted mismatched media')


if __name__=='__main__':
    a,b = [wf.read(OUT/(key+'.json')) for key in ('Welcome','coat')]
    x,y = [ROOT/v['state']['package'] for v in (a,b)]
    first,last = a['state']['exchange']['cuts'][1]
    diff = np.abs(sample(x,first,last).astype('int16')-sample(y,first,last))
    face = diff[:,12:280,24:256].mean(axis=(1,2,3))
    jacket = diff[:,392:453,50:230].mean(axis=(1,2,3))
    report = dict(frames=last-first,span=[first,last],face=[244,122,476,390],coat=[270,502,450,563],
                  averageFace=float(face.mean()),maxFace=float(face.max()),minCoat=float(jacket.min()),
                  averageCoat=float(jacket.mean()),units='mean absolute RGB difference, 0-255, scaled to 720x1280',
                  rejected= [reject(y/'Welcome.mp4','Welcome','s02')])
    assert face.max()<4 and jacket.min()>30, report
    print(report)
    wf.atomic(OUT/'pixels.json',report)
