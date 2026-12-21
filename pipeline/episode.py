"""Build variable-length episodes. CLI receives project files, leaves D3 active index alone."""
import argparse, re, shutil, sys, wave
from pathlib import Path
from . import picture as pic, cut, review, studio, titles, voiceflow as wf
from .tools import prism_audio
ROOT=pic.ROOT

def subtitles(tmp,t,cues,*,reading=False):
    files=[[],[]]
    ass=[titles.styles]
    english=pic.art.font(70,0)
    chinese=pic.art.font(44,3)
    def highlight(s):
        return re.sub(r'\b(translucent|transparent|trans|luc|across|light|frosted|moth)\b',
                      lambda m:r'{\1c&H86CBFF&}'+m[0]+r'{\1c&HD8EEFF&}',s,flags=re.I)
    for n,(c,vo) in enumerate(zip(t['cues'],cues,strict=True),1):
        at=vo['start']/48000
        a=max(0,at-.06)
        limit=c['until']/48000
        b=min(limit-.085,max(at+1.52,vo['stop']/48000+.37,at+len(c['en'])/14))
        if reading:
            a=(t['cues'][n-2]['until']/48000 if n>1 else 0)+.12
            b=limit-.16
        if not a<b or round(a*100)>=round(b*100):raise ValueError('No caption window '+c['id'])
        for lines,s in zip(files,[c['en'],c['zh']]):
            if re.search(r'[{}\\\r\n]',s):raise ValueError('Unsafe title')
            lines.append(f'{n}\n{titles.stamp(a)} --> {titles.stamp(b)}\n{s}\n')
        en=c['en']
        lines=[en]
        if english.getlength(en)>1030 and ' ' in en:
            splits=[(en[:i],en[i+1:]) for i,k in enumerate(en) if k==' ']
            lines=min(splits,key=lambda x:max(map(english.getlength,x))-(95 if x[0].endswith(',') else 0))
        stamp=f'{titles.stamp(a,1)},{titles.stamp(b,1)}'
        for j,s in enumerate(lines):
            fs=min(72,int(940*70/max(1,english.getlength(s))))
            if fs<45:raise ValueError('Too wide '+c['id'])
            y=1572 if len(lines)==1 else 1532+77*j
            ass.append(rf'Dialogue: 0,{stamp},En,,0,0,0,,{{\pos(540,{y})\fs{fs}\fad(86,115)}}{s if reading else highlight(s)}')
        z=c['zh']
        fs=min(43,int(940*44/max(1,chinese.getlength(z)+len(z))))
        if fs<32:raise ValueError('Chinese too wide '+c['id'])
        ass.append(rf'Dialogue: 0,{stamp},Zh,,0,0,0,,{{\pos(540,1700)\fs{fs}\fad(100,125)}}{z}')
    if reading:ass.append('')
    for name,rows in zip(['English.srt','Chinese.srt','Bilingual.ass'],[*files,ass]):
        (tmp/name).write_text('\n'.join(rows),'utf8')

def make(t,limit=0):
    b=studio.Build(ROOT)
    dest=ROOT/'projects'/t['id']/t['version'][:18]
    dest.mkdir(parents=True,exist_ok=True)
    story=cut.speech_rows(t)
    try:
        b.current='voice'
        plan=wf.make_plan(story,'kokoro',t['samples']/48000)
        rep=wf.execute(plan,wf.HOME/'work',limit)
        if rep['status']!='verified':
            for x in rep['conflicts']:
                x['cue']=t['cues'][x['id']-1]['id']
            wf.atomic(dest/'conflict.json',rep)
            raise cut.Conflict('voice_overflow',conflicts=rep['conflicts'])
        job=wf.HOME/'work/jobs'/rep['job']
        cues=wf.read(job/'cues.json')
        if rep['samples']!=t['samples'] or [c['start'] for c in cues]!=[c['at'] for c in t['cues']]:
            raise ValueError('Audio clock mismatch')
        for c,vo in zip(t['cues'],cues,strict=True):
            c.update(take=vo['key'],spoken_end=vo['stop'])
        wf.atomic(dest/'timeline.json',t)
        clean=pic.picture(t,b)
        reference=all(s['scene']['style']=='clip' for s in t['shots']) and t['id']=='spect'
        engine=wf.digest(Path(__file__))
        def caption(tmp):
            if reference:titles.captions(story,cues,tmp)
            else:subtitles(tmp,t,cues)
        sub=b.stage('titles',[engine,wf.digest(Path(titles.__file__)),reference,t['cues'],
               [wf.digest(Path('C:/Windows/Fonts')/f) for f in pic.art.FILES]],
               ['English.srt','Chinese.srt','Bilingual.ass'],caption)
        if reference:
            # Frozen original delivery, independent of D3's active version.
            original=wf.read(studio.ROOT/'versions/72bb9ac81ec2124866e5.json')['result']
            def equal(value,expected,name):
                if value!=expected:raise ValueError('Roundtrip mismatch '+name)
            equal(rep['job'],original['speech'],'speech')
            equal(wf.digest(clean),original['nodes']['motion']['outputs']['clean.mp4'],'clean')
            equal(b.nodes['titles']['outputs'],original['nodes']['captions']['outputs'],'titles')
            mix=studio.ROOT/original['nodes']['mix']['path']
            for k,h in original['nodes']['mix']['outputs'].items():equal(wf.digest(mix/k),h,k)
            final=studio.ROOT/original['nodes']['delivery']['path']/'Spect.mp4'
            equal(wf.digest(final),original['nodes']['delivery']['outputs']['Spect.mp4'],'master')
        else:
            def sound(tmp):
                report=prism_audio.render(job/'voice.wav',t['events'],tmp)
                if report['frames']!=t['samples'] or report['cost']!=0:raise ValueError('Invalid mix')
            mix=b.stage('sound',[wf.digest(Path(prism_audio.__file__)),rep['sha256'],t['events']],
                    ['voice.wav','music.wav','sfx.wav','master.wav'],sound)
            def burn(tmp):
                shutil.copyfile(sub/'Bilingual.ass',tmp/'Bilingual.ass')
                end=t['samples']/48000
                vf=('scale=1080:1920:flags=lanczos:in_color_matrix=bt601:out_color_matrix=bt709,setsar=1,'
                    'ass=Bilingual.ass,format=yuv420p,fade=t=out:st='+str(max(0,end-.49))+':d=0.48')
                pic.command(tmp,'-i',clean,'-vf',vf,'-an','-c:v','libx264','-preset','veryfast','-threads','8',
                            '-crf','15','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','picture.mp4')
            picture=b.stage('burn',[engine,wf.digest(clean),b.nodes['titles']['path']],['picture.mp4'],burn)
            def mux(tmp):
                pic.command(tmp,'-i',picture/'picture.mp4','-i',mix/'master.wav','-c:v','copy','-c:a','aac',
                            '-b:a','256k','-movflags','+faststart','episode.mp4')
                pic.verify(tmp/'episode.mp4',t,t['frames'],(1080,1920),True)
            out=b.stage('deliver',[engine,wf.digest(picture/'picture.mp4'),wf.digest(mix/'master.wav')],['episode.mp4'],mux)
            final=out/'episode.mp4'
        result=dict(id=t['id'],version=t['version'],frames=t['frames'],samples=t['samples'],
                shots=len(t['shots']),lines=len(cues),edits={k:len(v) for k,v in t['edits'].items()},
                cost=0,new_takes=rep['calls'],audio_job=rep['job'],roundtrip=reference,video=str(final),
                sha256=wf.digest(final),clean=str(clean),stems=str(mix),titles=str(sub),nodes=b.nodes)
        wf.atomic(dest/'receipt.json',result)
        wf.atomic(ROOT/(t['id']+'-latest.json'),dict(receipt=str(dest/'receipt.json'),**result))
        b.event('verified',project=t['id'],version=t['version'])
        print(wf.encode(dict(id=t['id'],video=str(final),new_takes=rep['calls'],frames=t['frames'],
                       built=[k for k,v in b.nodes.items() if not v['hit']])),flush=True)
        return result
    except Exception as e:
        b.event('failed',code=type(e).__name__,message=str(e)[:500]);raise

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('files',nargs='+',type=Path)
    ap.add_argument('--max-new',type=int,default=0,help='total offline synthesis allowance across files')
    args=ap.parse_args()
    remaining=args.max_new
    with wf.exclusive(ROOT):
        for path in args.files:
            try:
                t=cut.compile_project(wf.read(path))
                rep=make(t,remaining)
                remaining-=rep['new_takes']
            except cut.Conflict as e:
                print(wf.encode(e.report))
                return 2
if __name__=='__main__':sys.exit(main())

