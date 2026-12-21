"""Offline Mandarin synthesis and a continuous stereo score for dialogue films."""
from pathlib import Path
from functools import lru_cache
import sys
import re
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
from .tools import speech
from .desk_core import check

R=48000
from .paths import PYTHON_LIBS as TOOLS


@lru_cache(maxsize=1)
def engine():
    if str(TOOLS) not in sys.path:
        sys.path.insert(0,str(TOOLS))
    base=TOOLS/'vits-melo-tts-zh_en'
    check((base/'model.onnx').is_file(),'请先安装本地 MeloTTS 音色，未改用系统配音')
    import sherpa_onnx as so
    vits=so.OfflineTtsVitsModelConfig(model=str(base/'model.onnx'),
        tokens=str(base/'tokens.txt'),lexicon=str(base/'lexicon.txt'),
        noise_scale=.48,noise_scale_w=.55)
    cfg=so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=vits,num_threads=4),
        rule_fsts=','.join(str(base/f'{n}.fst') for n in ('phone','date','number','new_heteronym')))
    check(cfg.validate(),'请检查离线中文音色')
    return so.OfflineTts(cfg)


def take(tmp,index,line,voice):
    # Melo may drop very short clauses before a Chinese comma.
    spoken=re.sub(r'^([\u4e00-\u9fff]{1,2})，(?=[\u4e00-\u9fff])',r'\1',line)
    audio=engine().generate(spoken,sid=0,speed=.89 if '慢读' in voice else .98)
    x=speech._resample(np.array(audio.samples),audio.sample_rate)
    x=sosfilt(butter(2,78,fs=R,btype='highpass',output='sos'),x)
    active=np.flatnonzero(abs(x)>.002)
    check(len(active)>0,'中文神经配音为空')
    x=x[max(0,active[0]-1440):active[-1]+3360]
    x=.74*np.tanh(x*1.6/np.max(abs(x)))
    speech._write_wav(tmp/f'line-{index}.wav',speech._to_pcm16(x))
    return x


def nocturne(folder,d,seconds):
    """Sympathetic partials, unison drift, stereo room, wind and rail joints."""
    y=np.zeros((R*seconds,2))
    rng=np.random.default_rng(8126)
    def key(at,midi,gain,pan):
        start=round(at*R)
        a=y[start:start+6*R]
        if not len(a):return
        t=np.arange(len(a))/R
        hz=440*2**((midi-69)/12)
        wave=np.zeros_like(t)
        for j,g in enumerate([1,.51,.21,.18,.063,.055,.038,.023,.018,.012,.008],1):
            phase=2*np.pi*hz*j*(1+.00013*j*j)*t
            wave+=g*(np.sin(phase)+.68*np.sin(phase*1.0017+.24))*np.exp(-(.62+j*.25)*t)
        wave*=np.minimum(1,t/.012)*np.minimum(1,(len(t)/R-t)*6)
        a+=wave[:,None]*gain*np.array([1-pan,1+pan])
    # Two phrases, with silence before the last answer.
    for start in range(0,seconds,18):
        for at,n,v in [(0,38,1),(.17,57,.72),(.64,64,.8),(1.8,66,.65),
                       (3.76,35,.86),(4,54,.6),(4.55,62,.77),(6.17,57,.62),
                       (7.9,31,1),(8.2,50,.48),(8.6,57,.84),(9.25,61,.78),
                       (10.12,62,.52),(12.64,33,.75),(12.87,52,.55),(13.6,59,.48),
                       (15.65,38,.86),(15.86,57,.56),(16.19,64,.5)]:
            key(start+at,n,.055*v,(n-52)/80)
    for ch in range(2):
        t=np.arange(2*R)/R
        ir=rng.normal(size=len(t))*np.exp(-3.4*t)
        ir[:1200]=0
        wet=fftconvolve(y[:,ch],ir/np.linalg.norm(ir))[:len(y)]
        y[:,ch]+=.38*sosfilt(butter(2,4100,fs=R,output='sos'),wet)
    t=np.arange(len(y))/R
    at=0
    for s in d['shots']:
        if s['scene'] in ['车窗','列车']:
            center=at+s['seconds']*.48
            env=np.exp(-((t-center)/(s['seconds']*.43))**2)
            pulse=np.mod(t,.53)
            taps=np.exp(-pulse*28)+np.exp(-np.mod(pulse+.13,.53)*28)
            for c in range(2):
                def noise(lo,hi):
                    x=sosfilt(butter(2,(lo,hi),fs=R,btype='bandpass',output='sos'),rng.normal(size=len(y)))
                    return x/x.std()
                train=noise(40,145)*.66+noise(250,1800)*(.14+.48*taps)
                y[:,c]+=train*env*(.032 if s['scene']=='车窗' else .014)*(1+(2*c-1)*.47*np.tanh(t-center))
        at+=s['seconds']
    y*=np.minimum(1,t/.18)[:,None]*np.clip((seconds-t)/1.45,0,1)[:,None]
    return y


def take_key(line,voice):
    from . import voiceflow as wf
    return wf.key(['Melo-v1',wf.digest(Path(__file__)),line,voice])


def publish_take(cache,src,line,voice):
    """Install a verified mono take. Keep previously published takes immutable."""
    from . import voiceflow as wf
    from uuid import uuid4
    import shutil
    samples,rate=speech._read_wav_mono(src)
    check(rate==R and 0<len(samples)<R*60 and 0<np.max(abs(samples))<1,'配音轨格式有误')
    key=take_key(line,voice)
    cache.mkdir(parents=True,exist_ok=True)
    dest=cache/(key+'.wav')
    with wf.exclusive(cache):
        if not dest.exists():
            tmp=cache/(uuid4().hex+'.wav')
            shutil.copyfile(src,tmp)
            tmp.rename(dest)
            wf.atomic(cache/(key+'.json'),dict(sha=wf.digest(dest)))


def cached_take(tmp,index,line,voice):
    from . import voiceflow as wf
    import shutil
    cache=tmp.parent/'idea-voices'
    key=take_key(line,voice)
    path=tmp/f'line-{index}.wav'
    src=cache/(key+'.wav')
    stamp=cache/(key+'.json')
    if stamp.exists() and src.exists() and wf.read(stamp)['sha']==wf.digest(src):
        shutil.copyfile(src,path)
        return speech._read_wav_mono(path)[0],True
    take(tmp,index,line,voice)
    publish_take(cache,path,line,voice)
    return speech._read_wav_mono(path)[0],False
