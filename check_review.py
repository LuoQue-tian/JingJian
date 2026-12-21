"""Verify the three 12s guide fixtures at matched times. No Resolve or user data needed."""
import numpy as np
import shutil
import subprocess
from pathlib import Path
d=Path(__file__).resolve().parent/'rc'/'demo'
exe=shutil.which('ffmpeg') or str(d.parent/'tools'/'ffmpeg.exe')
frames=[0,65,119,120,135,150,165,180,195,210,225,239,240,285,359]
def ff(name,args):
 return subprocess.check_output([exe,'-v','error','-i',str(d/name),*args,'pipe:1'])
def images(name):
 return np.frombuffer(ff(name,['-vf','select='+'+'.join('eq(n\\,%d)'%n for n in frames)+',scale=540:960,format=gray','-fps_mode','passthrough','-f','rawvideo']),np.uint8).reshape(-1,960,540).astype(float)
def audio(name):
 return np.frombuffer(ff(name,['-vn','-ac','1','-ar','48000','-f','f32le']),np.float32)[:576000]
for name,zoom in [('Welcome-B.mp4',100),('Welcome-C.mp4',50)]:
    print(name)
    a,b=map(images,['Welcome.mp4',name])
    y,x=np.mgrid[2:958:3,2:538:3]
    for i,n in enumerate(frames):
     def delta(s):
      z=a[i,np.rint(479.5+(y-479.5)/s).astype(int),np.rint(269.5+(x-269.5)/s).astype(int)]
      return round(abs(z-b[i,y,x]).mean(),3)
     _,best=min((delta(z/1000),z) for z in range(1000,1111))
     t=max(0,min(1,(n-120)/119))
     expected=1050 if n>=240 else 1000+zoom*t**3*(10+t*(-15+6*t))
     print(n,best,round(expected,1))
     assert abs(best-expected)<=4
    u,v=map(audio,['Welcome.mp4',name])
    print('audio',len(u),len(v),np.corrcoef(u,v)[0,1])
    c=np.fft.irfft(np.fft.rfft(u)*np.conj(np.fft.rfft(v)))
    print('lag',np.argmax(c) if np.argmax(c)<len(u)//2 else np.argmax(c)-len(u))

    assert len(u)==len(v)==576000 and np.corrcoef(u,v)[0,1]>.995 and np.argmax(c)==0
