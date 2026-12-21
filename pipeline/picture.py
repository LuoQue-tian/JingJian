"""D4 frame providers. Render each local shot once; consume predecessor handles on entry."""
import subprocess, shutil, sys, json, hashlib
from pathlib import Path
from PIL import Image
from . import voiceflow as wf, nocturne as art, studio, cut

ROOT=wf.HOME/'timeline-work'
from .runtime_bins import pair
FF=pair()[0]
if FF is None:raise RuntimeError('FFmpeg unavailable. Run pipeline/Open-Settings.cmd')
PROBE=FF.with_name('ffprobe.exe')
def command(tmp,*args):
    subprocess.run([FF,'-nostdin','-v','error','-y',*args],cwd=tmp,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

def draw(s,n,fps):
    return art.frame(s['scene'],n,s['frames'],fps)

def generate(tmp,shot,prev,rate):
    fps=rate[0]/rate[1]
    fade=shot['dissolve']
    out=tmp/'clip.mp4'
    if shot['scene']['style']=='clip':
        scene=shot['scene']
        path=wf.FINE/'cache/1fa044483198c836'/scene['file']
        if fade or not path.resolve().is_relative_to(wf.FINE.resolve()) or wf.digest(path)!=scene['sha256']:
            raise ValueError('Invalid source clip or handles')
        shutil.copyfile(path,out)
        return
    if shot['scene']['style']!='nocturne':raise ValueError('No such scene provider')
    p=subprocess.Popen([FF,'-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','720x1280',
          '-r',f'{rate[0]}/{rate[1]}','-i','-','-an','-c:v','libx264','-crf','13','-bf','0',
          '-preset','veryfast','-threads','5','-pix_fmt','yuv420p',out],stdin=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        for i in range(shot['frames']):
            im=draw(shot,i,fps)
            if i<fade:
                tail=draw(prev,prev['frames']+i,fps)
                im=Image.blend(tail,im,art.ease((i+1)/(fade+1)))
            p.stdin.write(im.tobytes())
    finally:
        p.stdin.close()
        p.wait()
    if p.returncode:raise ValueError('Frame encoder failed')

def verify(path,t,frames,size=(720,1280),audio=False):
    from fractions import Fraction
    r=subprocess.run([PROBE,'-v','error','-show_streams','-count_frames','-of','json',path],
                     capture_output=True,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if r.stderr.strip():raise ValueError(r.stderr.decode(errors='replace')[:240])
    streams=json.loads(r.stdout)['streams']
    v=next(s for s in streams if s['codec_type']=='video')
    a=[s for s in streams if s['codec_type']=='audio']
    if ((v['width'],v['height'])!=size or int(v['nb_read_frames'])!=frames or
           Fraction(v['avg_frame_rate'])!=Fraction(*t['fps'])):raise ValueError('Video QC '+str(path))
    if audio:
        if (len(a)!=1 or a[0]['sample_rate']!='48000' or a[0]['channels']!=2 or
           abs(float(a[0]['duration'])-t['samples']/48000)>t['fps'][1]/t['fps'][0]):raise ValueError('Audio QC')
    elif a:raise ValueError('Expected silent picture')

def picture(t,b):
    prev=None
    clips=[]
    fonts=[wf.digest(Path('C:/Windows/Fonts')/name) for name in art.FILES]
    code=[wf.digest(Path(__file__)),wf.digest(Path(art.__file__)),fonts,Image.__version__,wf.digest(FF)]
    for shot in t['shots']:
        def work(tmp):
            generate(tmp,shot,prev,t['fps'])
            verify(tmp/'clip.mp4',t,shot['frames'])
        node='shot-'+shot['id']
        folder=b.stage(node,[code,shot['key']],['clip.mp4'],work)
        clips.append(folder/'clip.mp4')
        prev=shot
    def join(tmp):
        (tmp/'list.txt').write_text(''.join("file '"+p.as_posix()+"'\n" for p in clips),'utf8')
        command(tmp,'-f','concat','-safe','0','-i','list.txt','-c','copy','clean.mp4')
        verify(tmp/'clean.mp4',t,t['frames'])
    return b.stage('sequence',[t['fps'],*map(wf.digest,clips)],['clean.mp4'],join)/'clean.mp4'

def project(name):
    path=wf.HOME/(name+'.json')
    if name=='spect':
        src=cut.resolve_spect()
        if not path.exists():wf.atomic(path,src)
        if wf.read(path)!=src:raise ValueError('Spect source changed since import')
    return cut.compile_project(wf.read(path))

if __name__=='__main__':
    with wf.exclusive(ROOT):
        for name in sys.argv[1:]:
            t=project(name)
            b=studio.Build(ROOT)
            wf.atomic(ROOT/(name+'-timeline.json'),t)
            out=picture(t,b)
            print(name,out,wf.digest(out),flush=True)

