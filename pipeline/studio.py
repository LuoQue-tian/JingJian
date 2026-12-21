"""Offline Spect 75 build. Run python -B -m pipeline.studio from P2."""
import argparse, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from . import voiceflow as wf, titles
from .tools import soundtrack

ROOT=wf.HOME/'studio-work'

class Build:
    def __init__(self,root):
        self.root=root
        self.nodes={}
        self.current='init'

    def event(self,status,**details):
        item=dict(time=time.time(),node=self.current,status=status,**details)
        wf.atomic(self.root/'state.json',item)
        with (self.root/'events.jsonl').open('a',encoding='utf8') as f:
            f.write(wf.encode(item)+'\n')

    def stage(self,name,inputs,files,action):
        self.current=name
        key=wf.key([name,inputs,files])
        dest=self.root/name/key[:20]
        dest.mkdir(parents=True,exist_ok=True)
        def hashes(folder):
            return {k:wf.digest(folder/k) for k in files if (folder/k).stat().st_size}
        try:
            old=wf.read(dest/'receipt.json')
            ok=old['key']==key and len(old['outputs'])==len(files) and old['outputs']==hashes(dest)
        except (OSError,ValueError,KeyError,TypeError):ok=False
        if not ok:
            self.event('running',key=key)
            with tempfile.TemporaryDirectory(dir=dest) as tmp:
                tmp=Path(tmp)
                action(tmp)
                outputs=hashes(tmp)
                if len(outputs)!=len(files):raise ValueError('empty artifact')
                for k in files:os.replace(tmp/k,dest/k)
                old=dict(key=key,inputs=inputs,outputs=outputs,cost=0)
                wf.atomic(dest/'receipt.json',old)
        self.nodes[name]=dict(path=dest.relative_to(self.root).as_posix(),hit=ok,outputs=old['outputs'])
        self.event('reused' if ok else 'built',key=key)
        return dest

def grade_map(items,starts):
    out={}
    for item in items:
        a,x=item.split('=')
        a=int(a)
        v=float(x)
        if a not in starts or not 0<=v<=2 or a in out:raise ValueError('Invalid shot or saturation')
        out[a]=v
    return out

def verify(ff,path,frames,size,audio=False):
    probe=Path(ff).with_name('ffprobe.exe')
    raw=subprocess.check_output([probe,'-v','error','-count_frames','-show_streams','-of','json',path],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    streams=json.loads(raw)['streams']
    v=next(s for s in streams if s['codec_type']=='video')
    if (v['width'],v['height'])!=size or int(v['nb_read_frames'])!=frames or v['avg_frame_rate']!='30/1':
        raise ValueError(f'Bad video {path}')
    if audio:
        a=next(s for s in streams if s['codec_type']=='audio')
        if a['channels']!=2 or int(a['sample_rate'])!=48000 or abs(float(a['duration'])-75)>1/30:
            raise ValueError('Bad audio')
    elif len(streams)!=1:raise ValueError('Expected silent clip')

def run(b,args):
    story=wf.read(args.story)
    if args.provider=='sapi':story[0][4]=1.37
    sys.path.insert(0,str(wf.FINE))
    import director as d
    grades=grade_map(args.grade,d.sections[:-1])
    ff=Path(d.ff)
    version=subprocess.check_output([ff,'-version'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).splitlines()[0].decode()
    def encode(tmp,*args):
        subprocess.run([ff,'-nostdin','-y','-v','error',*args],cwd=tmp,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

    b.current='speech'
    rep=wf.execute(wf.make_plan(story,args.provider,75),wf.HOME/'work',args.max_new)
    if rep['status']!='verified':raise ValueError(rep)
    speech=wf.HOME/'work/jobs'/rep['job']
    cues=wf.read(speech/'cues.json')
    timing=[[c['start'],c['stop']] for c in cues]
    captions=b.stage('captions',[wf.digest(Path(titles.__file__)),timing,[r[1:3] for r in story],
                     *[wf.digest(Path('C:/Windows/Fonts')/k) for k in ['georgiai.ttf','msyh.ttc']]],
                     ['English.srt','Chinese.srt','Bilingual.ass'],lambda t:titles.captions(story,cues,t))
    sound=wf.digest(Path(soundtrack.__file__))
    music=b.stage('score',[sound,wf.digest(soundtrack._RAIL_SFX)],['score.wav','sfx.wav'],soundtrack.score)
    master=b.stage('mix',[sound,rep['sha256'],timing,b.nodes['score']['outputs'],args.music_db,args.sfx_db],
                   ['voice.wav','music.wav','sfx.wav','master.wav'],
                   lambda t:soundtrack.mix(speech/'voice.wav',music/'score.wav',music/'sfx.wav',cues,t,
                                           music_db=args.music_db,sfx_db=args.sfx_db))
    result=dict(speech=rep['job'],new_takes=rep['calls'],provider=args.provider,cost=0,nodes=b.nodes,
                story=wf.key(story),grades=grades,music_db=args.music_db,sfx_db=args.sfx_db)
    if args.until=='mix':return result
    seed=wf.read(wf.HOME/'seed.json')
    clips=[]
    for i,(a,end) in enumerate(zip(d.sections,d.sections[1:])):
        clip=f'{a:04}.mp4'
        def motion(tmp):
            path=d.cache/clip
            if d.cache.name=='1fa044483198c836' and path.exists() and wf.digest(path)==seed[clip]:
                shutil.copyfile(path,tmp/clip)
            else:
                saved=d.cache
                try:
                    d.cache=tmp
                    d.render(i)
                finally:d.cache=saved
            if grades.get(a,1)!=1:
                encode(tmp,'-i',clip,'-vf','eq=saturation='+str(grades[a]),'-an','-c:v','libx264',
                       '-preset','veryfast','-crf','12','-bf','0','graded.mp4')
                os.replace(tmp/'graded.mp4',tmp/clip)
            verify(ff,tmp/clip,end-a,(720,1280))
        folder=b.stage('shot-'+str(a),[d.cache.name,version,a,end,grades.get(a,1),1],[clip],motion)
        clips.append(folder/clip)
    def join(tmp):
        (tmp/'list.txt').write_text(''.join("file '"+p.as_posix()+"'\n" for p in clips),'utf8')
        encode(tmp,'-f','concat','-safe','0','-i','list.txt','-c','copy','clean.mp4')
        verify(ff,tmp/'clean.mp4',2250,(720,1280))
    clean=b.stage('motion',[version,*map(wf.digest,clips)],['clean.mp4'],join)
    if args.until=='motion':return result
    vf='scale=1080:1920:flags=lanczos:in_color_matrix=bt601:out_color_matrix=bt709,setsar=1,ass=Bilingual.ass,format=yuv420p'
    def burn(tmp):
        shutil.copyfile(captions/'Bilingual.ass',tmp/'Bilingual.ass')
        encode(tmp,'-i',clean/'clean.mp4','-vf',vf,'-an','-c:v','libx264','-preset','veryfast',
               '-crf','15','-threads','8','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','picture.mp4')
        verify(ff,tmp/'picture.mp4',2250,(1080,1920))
    picture=b.stage('picture',[version,vf,wf.digest(clean/'clean.mp4'),b.nodes['captions']['path'],1],['picture.mp4'],burn)
    def mux(tmp):
        encode(tmp,'-i',picture/'picture.mp4','-i',master/'master.wav','-c:v','copy','-c:a','aac',
               '-b:a','256k','-movflags','+faststart','Spect.mp4')
        verify(ff,tmp/'Spect.mp4',2250,(1080,1920),True)
    dest=b.stage('delivery',[version,wf.digest(picture/'picture.mp4'),wf.digest(master/'master.wav'),1],['Spect.mp4'],mux)
    result['video']=str(dest/'Spect.mp4')
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--story',type=Path,default=wf.FINE/'story.json')
    parser.add_argument('--provider',choices=['kokoro','sapi'],default='kokoro')
    parser.add_argument('--max-new',default=0,type=int)
    parser.add_argument('--music-db',default=0.,type=float)
    parser.add_argument('--sfx-db',default=0.,type=float)
    parser.add_argument('--grade',action='append',default=[],metavar='START_FRAME=SATURATION')
    parser.add_argument('--until',choices=['mix','motion','delivery'],default='delivery')
    args=parser.parse_args()
    with wf.exclusive(ROOT):
        b=Build(ROOT)
        try:
            result=run(b,args)
            built=[k for k,v in b.nodes.items() if not v['hit']]
            index=ROOT/('latest-'+args.until+'.json')
            wf.atomic(index,result)
            if args.until=='delivery':
                b.current='review'
                from .review import publish
                publish(ROOT)
            b.event('complete',index=index.name,built=built)
            print(wf.encode(dict(video=result.get('video'),new_takes=result['new_takes'],built=built,reused=len(b.nodes)-len(built))))
        except Exception as exc:
            b.event('failed',error=type(exc).__name__,message=str(exc)[:360])
            raise

if __name__=='__main__':main()
