"""Structured English briefs to offline preview + editable handoff, separate from the frozen F2 pipeline."""
import json,math,os,re,sys,shutil,tempfile
from pathlib import Path
from . import planner as pl,executor as ex,film_tools as tools,film_audio as sound,local_english as speech
from . import voiceflow as wf,field_scene as art,episode,resolve_bridge as bridge,master_av as av,picture as pic
from .executor import check
from . import continuity
from .paths import LESSONS as ROOT
FILTER='scale=1080:1920:flags=lanczos:in_color_matrix=bt601:out_color_matrix=bt709,setsar=1,ass=Bilingual.ass,format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709'
def duration(en,zh):
    return max(4,math.ceil(max(len(en)/11,len(zh)/5,len(en.split())/2.25)+.72))

def translation(zh):
    check(type(zh)==str and zh.strip() and zh.isprintable() and not re.search(r'[{}\\]',zh) and len(zh)<=20,'字幕过长或含无效字符')

def choose(script):
    text=' '.join([script['word'],*[x[0] for x in script['lines']]]).lower()
    if re.search(r'\b(flash\w*|pulse\w*|intervals?|periodic|rhythm\w*)\b',text):return 'beat'
    if re.search(r'\b(obscur\w*|clouds?|veil\w*|fog|hidden|hide)\b',text):return 'veil'
    return 'focus'
SCORES={'电子轻拨弦':'field','暖调琶音':'Resilient'}

def plan(script,*,style=None,music='电子轻拨弦',audience='英语学习者',cast=None,tone='style',lengths=None):
    check(isinstance(script,dict) and set(script)=={'word','lines'},'需要 word 与 lines 两个字段')
    word=script['word'];lines=script['lines']
    check(type(word)==str and re.fullmatch('[A-Za-z]{2,22}',word) and word.upper() not in ('AUX','NUL','PRN','CON'),'请使用安全的英文单词')
    check(isinstance(lines,list) and 2<=len(lines)<=8,'需要 2 至 8 个镜头')
    for row in lines:
        check(type(row)==list and len(row)==3 and all(type(x)==str and x.strip() and x.isprintable() for x in row),'每镜需要英文、翻译和画面短语')
        en,zh,title=row
        check(re.fullmatch("[A-Za-z ,.!?'-]{2,60}",en) and re.search('[A-Za-z]',en),'字幕过长或含无效字符')
        translation(zh)
        check(re.fullmatch("[A-Za-z ,.!?'-]{1,28}",title),'画面短语不适配')
        art.fit(title,47,580)
    art.fit(word,105,618)
    layout=choose(script) if style is None else style
    check(isinstance(layout,str) and layout in art.LAYOUTS,'未知画面风格')
    check(isinstance(music,str) and music in SCORES,'未知配乐')
    asset,fx=art.LAYOUTS[layout]
    shots=[]
    for i,(en,zh,title) in enumerate(lines,1):
        seconds=duration(en,zh)
        if lengths is not None:
            check(len(lengths)==len(lines) and type(lengths[i-1]) is int and seconds<=lengths[i-1]<=12,
                  f'第 {i} 镜需要 {seconds} 至 12 秒')
            seconds=lengths[i-1]
        shots.append(dict(id=f's{i:02}',seconds=seconds,en=en,zh=zh,direction=layout+'|'+title,asset=asset,fx=fx))
    brief=dict(topic=word,shots=shots,audience=audience,language='en',duration=sum(s['seconds'] for s in shots),
          aspect='9:16',voice=pl.MODEL,music=music,scope='internal-preview',target='local-review',budgetFen=0)
    p=pl.compile_plan(brief)
    check(p['ready'],str(p['errors']))
    check(tone in ('style','bella'),'未知音色')
    if tone!='style':
        p['brief']['tone']=tone
        for node in p['nodes']:
            if node['kind']=='voice':
                node['input']['tone']=tone
        p['nodes']=pl.order(p['nodes'])
        del p['id']
        p['id']=wf.key(p)
    if layout in continuity.CAST:
        continuity.bind(p,cast)
    else:
        check(cast is None,'非角色风格不能混入角色表')
    return p
def subs(tmp,b,deps):
    cues=[];vo=[];offset=0
    for s in b['shots']:
        c=wf.read(deps['caption/'+s['id']]/'caption.json')
        stop=offset+s['seconds']*48000
        cues.append(dict(id=s['id'],en=c['en'],zh=c['zh'],until=stop))
        vo.append(dict(start=offset+c['start'],stop=offset+c['stop']));offset=stop
    write_captions(tmp,[dict(x,**y) for x,y in zip(cues,vo,strict=True)])

def write_captions(tmp,actual):
    episode.subtitles(tmp,dict(cues=actual),actual,reading=True)
    wf.atomic(tmp/'timings.json',actual)
    en=av.srt(tmp/'English.srt',actual,'en')
    check(en==av.srt(tmp/'Chinese.srt',actual,'zh'),'字幕不同步')
    av.ass_structure(tmp/'Bilingual.ass',actual,en)
def build(tmp,node,p,deps,assets):
    b=p['brief'];kind,_,k=node['id'].partition('/')
    s=next((x for x in b['shots'] if x['id']==k),None)
    if kind=='script':
        wf.atomic(tmp/'script.json',dict(node['input'],ipa=speech.phonemes(s['en'])))
    elif kind=='voice':
        ipa=wf.read(deps['script/'+k]/'script.json')['ipa']
        path=tmp/'take.wav'
        info=wf.speech.synthesize(dict(provider='kokoro',tone=b.get('tone','style'),ipa=ipa,text=s['en'],speed=.97),path)
        check(info['cost']==0 and info['sha256']==wf.digest(path),'语音回执异常')
        data=sound.read(path);a=17280;z=a+len(data)
        check(z<=s['seconds']*48000-8640 and sound.np.max(abs(data))>.01,'配音超时或静音，请精简此句')
        wf.atomic(tmp/'cue.json',dict(start=a,stop=z,en=s['en'],samples=len(data),ipa=ipa))
    elif kind in ('board','motion'):
        scene=art.create(b['topic'],s,assets[s['asset']],len(b['shots']))
        if kind=='board':
            scene.frame(scene.n//2).save(tmp/'board.jpg',quality=94)
            wf.atomic(tmp/'layout.json',node['input'])
        else:scene.encode(tmp/'clip.mp4')
    elif kind=='subtitles':subs(tmp,b,deps)
    elif kind=='assembly':
        parts=[]
        for i,shot in enumerate(b['shots']):
            f='m'+str(i)+'.mp4';shutil.copyfile(deps['motion/'+shot['id']]/'clip.mp4',tmp/f)
            parts.append('file '+f)
        (tmp/'list.txt').write_text('\n'.join(parts)+'\n','ascii')
        shutil.copyfile(deps['subtitles']/'Bilingual.ass',tmp/'Bilingual.ass')
        pic.command(tmp,'-f','concat','-safe','1','-i','list.txt','-i',deps['mix']/'mix.wav','-map','0:v','-map','1:a',
            '-vf',FILTER,
            '-c:v','libx264','-preset','veryfast','-crf','15','-threads','6','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-c:a','aac','-b:a','256k','-movflags','+faststart','preview.mp4')
    elif kind=='review':
        src=deps['assembly']/'preview.mp4'
        total=b['duration']*30
        pic.verify(src,dict(fps=[30,1],samples=total*1600),total,(1080,1920),True)
        pic.command(tmp,'-xerror','-i',src,'-f','null','-')
        at=0;frames=[]
        for shot in b['shots']:
            frames.append(at+shot['seconds']*15);at+=shot['seconds']*30
        pic.command(tmp,'-i',src,'-vf',av.select(frames)+f',scale=270:480,tile={len(frames)}x1','-frames:v','1','-q:v','2','sheet.jpg')
        shutil.copyfile(src,tmp/'preview.mp4')
        wf.atomic(tmp/'review.json',dict(frames=total,samples=total*1600,sha256=wf.digest(src),decode=True,human='pending'))
    elif kind=='score':sound.score(tmp,SCORES[b['music']],b['duration'])
    else:
        tools.build(tmp,node,p,deps,assets)
        if kind=='handoff' and 'cast' in b['shots'][0]:
            continuity.inspect(tmp,p,assets)
def run(script,root=ROOT,stop=None,progress=None,*,locked=None,style=None,music='电子轻拨弦',audience='英语学习者',cast=None,tone='style',lengths=None):
    p=plan(script,style=style,music=music,audience=audience,cast=cast,tone=tone,lengths=lengths)
    if locked is not None:check(locked==p['lock'],'素材版本改变，请重新确认')
    check(p['externalCalls']==0 and p['estimatedFen']==0 and p['priceSource']=='local-only-v1' and pl.order(p['nodes'])==p['nodes'],'计划不安全')
    check(all(ex.NAMES[n['kind']]==n['tool'] for n in p['nodes']),'未知工具')
    assets=ex.shelf.resolve(p['lock'])
    b=p['brief'];key=p['id']
    versions=ex.engines()
    code=wf.digest(Path(__file__))
    g2p=speech.version()
    draws=wf.digest(Path(art.__file__))
    key=wf.key([p['id'],code,g2p,draws,versions])
    with wf.exclusive(root):
        job=root/'runs'/key;job.mkdir(parents=True,exist_ok=True)
        wf.atomic(job/'plan.json',p)
        rows=[];keys={};outputs={}
        def record(state,**extra):
            status=dict(status=state,run=key,plan=p['id'],layout=b['shots'][0]['direction'].split('|')[0],topic=b['topic'],duration=b['duration'],nodes=rows,externalCalls=0,costFen=0,**extra)
            wf.atomic(job/'state.json',status)
            if progress:progress(state,len(rows),len(p['nodes']),extra.get('current',''))
            return status
        for node in p['nodes']:
            kind=node['kind'];name=node['id']
            engine=wf.key([code,versions[kind],g2p if kind=='script' else None,draws if kind in ('motion','board') else None])
            signature=wf.key([name,node['key'],engine,[keys[i] for i in node['deps']],len(b['shots']) if kind=='board' else None])
            record('running',current=name)
            try:
                deps={k:outputs[k] for k in node['deps']}
                folder,status=ex.materialize(root,signature,node,engine,lambda tmp:build(tmp,node,p,deps,assets))
            except Exception as exc:
                record('failed',current=name,error=str(exc)[:240],recovery=node['recovery'])
                raise
            keys[name]=signature;outputs[name]=folder;rows.append(dict(id=name,status=status,key=signature))
            print(name,status,flush=True)
            if len(rows)==stop:return record('paused',current=name)
        try:
            package=outputs['handoff']
            dest=root/'deliveries'/key
            if not dest.exists():
                dest.parent.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryDirectory(dir=dest.parent) as td:
                    tmp=Path(td)/'delivery';shutil.copytree(package,tmp)
                    check(ex.verified(tmp,keys['handoff']),'文件复制异常')
                    tmp.rename(dest)
            check(ex.verified(dest,keys['handoff']),'已有交付发生变化，不覆盖')
            media=av.media(dest/(b['topic']+'.mp4'),b['duration'],True)
            check(all(media[k]=='bt709' for k in ('primaries','transfer','matrix')),'色彩声明异常')
            times=wf.read(dest/'timings.json')
            words=av.srt(dest/'English.srt',times,'en')
            safe=av.masks(dest,dest/(b['topic']+'.mp4'),words,None)
            check(max(i['bottomMarginBrightPixels'] for i in safe)<60,'下边距不安全')
            exchange=bridge.stage(b['topic'],dest,job/'exchange')
            return record('ready',package=str(dest.relative_to(root)),media=media,subtitles=safe,exchange=exchange,
                          human='pending',scope='internal-preview',resolveImported=False,publishable=False)
        except Exception as exc:
            record('failed',current='acceptance',error=str(exc)[:200],recovery='检查交接资料、字幕和媒体版本，保留原交付')
            raise
if __name__=='__main__':
    entries=wf.read(Path(sys.argv[1]))
    for script in (entries if isinstance(entries,list) else [entries]):
        result=run(script)
        print(result['topic'],result['status'],result['package'],flush=True)
