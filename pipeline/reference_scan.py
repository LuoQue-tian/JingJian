"""Local reference measurements. No cloud, source changes, exports or preference updates."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
from scipy.signal import find_peaks


def run(*args):
    return subprocess.check_output(list(args),stdin=subprocess.DEVNULL)


def scan(path):
    meta = json.loads(run('ffprobe','-v','error','-show_streams','-of','json',path))['streams']
    v,a = (next(s for s in meta if s['codec_type']==kind) for kind in ('video','audio'))
    ff = ('ffmpeg','-v','error','-nostdin','-i',path)
    h = round(144*v['height']/v['width'])
    raw = run(*ff,'-an','-vf',f'fps=10:start_time=0,scale=144:{h}:flags=area,format=gray',
              '-f','rawvideo','-')
    gray = np.frombuffer(raw,np.uint8).reshape(-1,h,144)
    # Ignore screen margins. Flashes, captions and camera motion can trigger peaks too.
    gray = gray[:,h//12:-h//12,8:-8]
    change = np.abs(np.diff(gray.astype(np.int16),axis=0)).mean(axis=(1,2))
    peaks,_ = find_peaks(change,height=14,prominence=9,distance=3)
    pcm = np.frombuffer(run(*ff,'-vn','-ac','1','-ar','16000','-f','f32le','-'),'<f4')
    rms = np.sqrt(np.mean(pcm[:len(pcm)//1600*1600].reshape(-1,1600)**2,axis=1))
    db = 20*np.log10(np.maximum(1e-6,rms))
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),duration=float(v['duration']),
                size=[v['width'],v['height']],frames=int(v['nb_frames']),audioHz=int(a['sample_rate']),
                audioChannels=a['channels'],durationAudio=float(a['duration']),
                visualPeaks=[round((int(p)+1)/10,1) for p in peaks],
                medianDelta=round(float(np.median(change)),2),
                audioP10P50P90=np.percentile(db,[10,50,90]).round(1).tolist(),
                bands=[dict(start=i//10,meanY=round(float(gray[i:i+100].mean()),1),
                            medianChange=round(float(np.median(change[i:i+100])),2),
                            medianDb=round(float(np.median(db[i:i+100])),1))
                       for i in range(0,len(change),100)])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('ids',nargs='+')
    args = ap.parse_args()
    results = {}
    for code in args.ids:
        if not code.isalnum():
            ap.error('Use an alphanumeric reference ID.')
        path, = [p for p in args.folder.glob('*.mp4') if code in p.name]
        results[code] = scan(path)
    print(json.dumps(results,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
