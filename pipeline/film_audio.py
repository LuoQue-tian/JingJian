"""Local performances and two instrumental sketches at 48 kHz."""
import wave
import numpy as np
from . import voiceflow as wf
R=48000
IPA={
 'Resilient':{
 'hook':'ə stˈɔɹm bˈɛndz ðə bɹˈænʧ. wˈʌt hˈæpənz nˈɛkst?',
 'reveal':'ɪt spɹˈɪŋz bˈæk. ðˈæt ɪz wʌt ɹɪzˈɪliənt mˈinz.',
 'roots':'ðə lˈætən ɹˈuts min bˈæk ænd ʤˈʌmp. θˈɪŋk əv bˈaʊnsɪŋ bˈæk.',
 'recall':'ʃi ɹɪkˈʌvɚd ˈæftɚ ə sˈɛtbæk. ʃi wəz ɹɪzˈɪliənt.'},
 'Intermittent':{
 'hook':'ðə sˈɪɡnəl əpˈɪɹz, dˌɪsəpˈɪɹz, ðɛn ɹɪtˈɜɹnz.',
 'reveal':'ɪt ɪz ˌɪntɚmˈɪtənt. ɪt stˈɑɹts ænd stˈɑps.',
 'roots':'ˈɪntɚ minz bɪtwˈin. nˈoʊtɪs ðə ɡˈæps bɪtwˈin pˈʌlsɪz.',
 'recall':'ɹˈeɪn kˈʌmz ænd ɡˈoʊz ɔl dˈeɪ. ˌɪntɚmˈɪtənt ɹˈeɪn.'}}
def read(p):
    with wave.open(str(p)) as w:
        c=w.getnchannels()
        if w.getframerate()!=R or w.getsampwidth()!=2 or c not in (1,2):raise ValueError('PCM format')
        return np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,c)/32768.
def write(p,x):
    if not np.all(np.isfinite(x)) or not 0<np.max(abs(x))<1:raise ValueError('Invalid signal '+p.name)
    with wave.open(str(p),'wb') as w:
        w.setparams((2,2,R,len(x),'NONE','NONE'))
        w.writeframes(np.rint(x*32767).astype('<i2').tobytes())
def voice(tmp,topic,k,s):
    out=tmp/'take.wav'
    ipa=IPA[topic][k]
    take=wf.speech.synthesize(dict(provider='kokoro',text=s['en'],ipa=ipa,speed=.97),out)
    if take['cost'] or take['sha256']!=wf.digest(out):raise ValueError('Unexpected voice receipt')
    data=read(out)
    start=round(.36*R)
    stop=start+len(data)
    if stop>s['seconds']*R-4800:raise ValueError(f'口播超时 {k} {stop/R:.3f}s，需改写或重新定时')
    if np.max(abs(data))<.01:raise ValueError('Silent take')
    wf.atomic(tmp/'cue.json',dict(start=start,stop=stop,ipa=ipa,en=s['en'],samples=len(data)))
def score(tmp,topic,seconds):
    warm=topic=='Resilient'
    y=np.zeros((seconds*R,2),float)
    def note(at,midi,amp,length,pan,pad=False):
        a=round(at*R)
        n=min(len(y)-a,round(length*R))
        if n<1:return
        t=np.arange(n)/R
        freq=440*2**((midi-69)/12)
        angle=2*np.pi*freq*t
        amp*=.95
        if pad:
            x=(np.sin(angle)+.32*np.sin(2*angle+.15*np.sin(3*t)))*np.sin(np.pi*t/(n/R))**1.6
        else:
            x=(np.sin(angle)+.32*np.sin(2.002*angle)*np.exp(-3*t)+.16*np.sin(angle*3.005)*np.exp(-6*t))
            x*=np.exp(-t*(2.55 if warm else 4.1))*np.minimum(t/.012,1)*np.minimum((n/R-t)/.12,1)
        y[a:a+n]+=amp*x[:,None]*np.array([1-pan,1+pan])
    chords=([[38,57,62,65,69],[34,53,60,62,65],[41,57,60,65,69],[36,55,60,64,67]] if warm else
            [[33,52,57,60,64],[29,48,53,57,60],[36,55,60,64,67],[31,50,55,59,62]])
    bar=seconds/8
    for i in range(8):
        chord=chords[i%4]
        for j in (0,1,3):note(i*bar,chord[j],.09 if j==0 else .035,bar*1.36,(j-1)*.09,True)
        for idx,j in enumerate([1,2,4,3,2,4] if warm else [2,4,0,0,3,0]):
            if j:note(i*bar+idx*bar/6,chord[j]+(12 if idx==5 else 0),.09,1.85,(-1)**idx*.22)
    y[8400:]+=y[:-8400,::-1]*.17
    y[-R:]*=np.linspace(1,0,R)[:,None]
    write(tmp/'score.wav',y)
def mix(tmp,b,deps):
    n=b['duration']*R
    voice=np.zeros((n,2));fx=voice.copy()
    music=read(deps['score']/'score.wav')
    gain=np.ones(n);pos=0
    for s in b['shots']:
        k=s['id']
        v=deps['voice/'+k]
        cue=wf.read(v/'cue.json')
        a,z=pos+cue['start'],pos+cue['stop']
        take=read(v/'take.wav')
        voice[a:z]=take*(.67/np.max(abs(take)))
        gain[a:z]=.46
        gain[a-9600:a]=np.linspace(1,.46,9600)
        end=min(n,z+14400)
        gain[z:end]=np.linspace(.46,1,end-z)
        hit=read(deps['fx/'+k]/'hit.wav')[:s['seconds']*R].copy()
        hit[-960:]*=np.linspace(1,0,min(960,len(hit)))[:,None]
        fx[pos:pos+len(hit)]=hit*(.125/np.max(abs(hit)))
        pos+=s['seconds']*R
    music*=gain[:,None]*.67
    y=voice+music+fx
    g=min(1,.89/np.max(abs(y)))
    for name,x in [('voice',voice),('music',music),('sfx',fx),('mix',y)]:write(tmp/(name+'.wav'),g*x)
