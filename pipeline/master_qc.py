"""G1. Package-bound offline evidence. Reads F2 pins, writes only master-work."""
import csv,hashlib,zipfile,tempfile,shutil,re,json,wave,subprocess
from pathlib import Path
from fractions import Fraction
import xml.etree.ElementTree as ET
import numpy as np
from . import picture as pic,roles,executor as ex,voiceflow as wf,shelf,master_av as av
from .executor import check

ROOT=wf.HOME/'master-work'
STEMS=('voice','music','sfx')
TRUSTED=roles.PINS

def unpack(topic,work):
    check(topic in TRUSTED,'未登记的选题')
    source=roles.FINAL/(topic+'.zip')
    local=work/(topic+'.zip')
    shutil.copyfile(source,local)
    check(wf.digest(local)==TRUSTED[topic],'归档指纹不一致，不展开')
    case=roles.source(topic)
    folder=work/topic
    folder.mkdir()
    files=case['receipt']['files']
    with zipfile.ZipFile(local) as z:
        expected={topic+'/'+n for n in [*files,'receipt.json','plan.json']}
        check(len(z.infolist())==len(expected) and set(z.namelist())==expected and z.testzip() is None,'归档结构或 CRC 不符')
        for name in sorted(expected):
            filename=name.split('/',1)[1]
            check(re.fullmatch('[A-Za-z0-9_.-]+',filename) and not filename.startswith('.'),'不安全的交付路径')
            with z.open(name) as src,(folder/filename).open('xb') as dst:shutil.copyfileobj(src,dst)
    return case,folder

def fingerprints(case,folder):
    expected=case['receipt']['files']
    result={}
    for name,h in expected.items():
        p=folder/name
        result[name]=dict(expected=h,observed=wf.digest(p) if p.is_file() and p.resolve().is_relative_to(folder.resolve()) else None)
    mismatch=[k for k,v in result.items() if v['expected']!=v['observed']]
    if wf.read(folder/'plan.json')!=case['plan']:mismatch.append('plan.json')
    if wf.read(folder/'receipt.json')!=case['receipt']:mismatch.append('receipt.json')
    extra=sorted({p.name for p in folder.iterdir()}-set(expected)-{'plan.json','receipt.json'})
    return dict(files=result,plan=case['plan']['id'],receipt=wf.key(case['receipt']),mismatch=mismatch,extra=extra)

def timeline(plan):
    pos=0;rows=[]
    for i,s in enumerate(plan['brief']['shots'],1):
        end=pos+30*s['seconds']
        rows.append(dict(shot=s['id'],source=f"{i:02d}-{s['id']}.mp4",startFrame=pos,endExclusive=end,fps=30))
        pos=end
    return rows
def csv_check(folder,rows):
    with (folder/'timeline.csv').open('r',encoding='utf-8-sig',newline='') as f:
        got=list(csv.DictReader(f))
    check(got==[{k:str(v) for k,v in x.items()} for x in rows],'CSV 镜头、帧区间或帧率不符')
    return rows
def seconds(t):
    check(re.fullmatch(r'\d+(?:/\d+)?s',t or ''),'非法时间单位')
    return Fraction(t[:-1])
def xml_check(folder,rows):
    raw=(folder/'timeline.fcpxml').read_text('utf-8-sig')
    check('<!ENTITY' not in raw and ' SYSTEM ' not in raw and ' PUBLIC ' not in raw,'外部引用被拒绝')
    doc=ET.fromstring(raw)
    check(doc.tag=='fcpxml' and doc.get('version')=='1.10','未知时间线版本')
    fmts=doc.findall('./resources/format')
    formats={f.get('id'):(f.get('width'),f.get('height'),seconds(f.get('frameDuration'))) for f in fmts}
    check(len(fmts)==2 and formats=={'r1':('1080','1920',Fraction(1,30)),'r2':('720','1280',Fraction(1,30))},'项目或素材格式不符')
    seqs=doc.findall('./library/event/project/sequence')
    check(len(seqs)==1,'序列数量异常')
    seq=seqs[0]
    total=Fraction(rows[-1]['endExclusive'],30)
    check(seq.get('format')=='r1' and seconds(seq.get('duration'))==total and seconds(seq.get('tcStart'))==0 and
        seq.get('audioLayout')=='stereo' and seq.get('audioRate')=='48k','项目时标或声音格式错误')
    assets=doc.findall('./resources/asset')
    refs={a.get('id'):a for a in assets}
    clips=seq.findall('./spine/asset-clip')
    check(len(refs)==len(assets)==len(rows)+3 and len(clips)==len(rows),'资源或镜头数量异常')
    used=set()
    def resolve(clip,name,offset,duration):
        key=clip.get('ref')
        check(key in refs and key not in used,'引用缺失或重复 '+str(key))
        asset=refs[key];used.add(key)
        links=asset.findall('media-rep')
        check(len(links)==1 and links[0].get('src')=='./'+name and links[0].get('kind')=='original-media' and
              (folder/name).is_file() and (folder/name).resolve().is_relative_to(folder.resolve()),'缺少或错连媒体 '+name)
        check(seconds(clip.get('offset'))==offset and seconds(clip.get('start'))==seconds(asset.get('start'))==0 and
              seconds(clip.get('duration'))==seconds(asset.get('duration'))==duration,'剪辑区间不符 '+name)
        return asset
    for row,c in zip(rows,clips,strict=True):
        a=resolve(c,row['source'],Fraction(row['startFrame'],30),Fraction(row['endExclusive']-row['startFrame'],30))
        check(a.get('hasVideo')=='1' and a.get('format')=='r2','镜头格式错误')
    attached=clips[0].findall('asset-clip')
    check(len(attached)==3 and len(seq.findall('.//asset-clip'))==len(rows)+3,'声音连接轨缺失或多余')
    byLane={c.get('lane'):c for c in attached}
    for i,stem in enumerate(STEMS,1):
        check(str(-i) in byLane,'分轨连接丢失 '+stem)
        a=resolve(byLane[str(-i)],stem+'.wav',0,total)
        check(a.get('audioRate')=='48000' and a.get('audioChannels')=='2' and a.get('hasAudio')=='1','音轨格式错误')
    return dict(version=doc.get('version'),shots=len(rows),linked=sorted(used),audioLanes=3,duration=int(total),resolveImport='pending')

def rights(plan):
    check(plan['brief']['scope']=='internal-preview' and plan['brief']['target']=='local-review','超出登记范围')
    check(plan['lock'],'无素材锁')
    paths=shelf.resolve(plan['lock'])
    catalog=wf.read(shelf.ROOT/'catalog.json')
    usage={}
    for shot in plan['brief']['shots']:
        for key in [shot['asset'],shot['fx'],plan['brief']['voice']]:
            for dep in shelf.select([key]):usage.setdefault(dep,[]).append(shot['id'])
    check(set(usage)==set(paths),'使用清单与版本锁不一致')
    records=[]
    for key,path in paths.items():
        a=catalog[key]
        src=shelf.file_at(shelf.PROJECT,a['source'])
        check(wf.key(a)==plan['lock'][key] and wf.digest(path)==a['sha256'] and wf.digest(src)==a['source_sha256'],'来源或内容漂移 '+key)
        check(a['scope']=='internal-preview','用途变化 '+key)
        records.append(dict(id=key,title=a['title'],source=a['source'],sourceHash=a['source_sha256'],objectHash=a['sha256'],
            recordHash=plan['lock'][key],scope=a['scope'],shots=sorted(set(usage[key])),publicUse='not-evidenced'))
    model=wf.engine('kokoro')
    check(model['files']==catalog[plan['brief']['voice']]['recipe']['model_hashes'] and
        all(n['input']['engine']==wf.key(model) for n in plan['nodes'] if n['kind']=='voice'),'声线模型版本漂移')
    return dict(assets=records,model=model['files'],blend=wf.speech.VOICE_BLEND,
        audioCode=wf.digest(wf.HOME/'film_audio.py'),motionCode=wf.digest(wf.HOME/'film_art.py'),
        fontFiles={f:wf.digest(Path('C:/Windows/Fonts')/f) for f in pic.art.FILES},scope='internal-preview',
        evidenceLimits='当前本机文件与计划、来源记录的比对不构成对外授权证明。声线样本仅用于版本参考。',
        missing=['素材及其依赖对外使用凭据','Kokoro 模型与混合声线的使用范围','字体使用凭据','程序配乐、动效与文案来源及对外使用确认'],
        publicUse='blocked',accountAuthorization='absent')

def audit(case,folder,proof=None):
    topic=case['topic'];plan=case['plan'];duration=plan['brief']['duration'];movie=folder/(topic+'.mp4')
    rows=timeline(plan);items=[]
    if proof:proof.mkdir(parents=True,exist_ok=True)
    def record(id,file,node,method,status,detail,interval=None):
        items.append(dict(id=id,file=file,node=node,method=method,status=status,detail=detail,
                          frames=interval or [0,duration*30]))
    def measure(id,file,node,method,fn,interval=None):
        try:
            data=fn()
            record(id,file,node,method,'pass',data,interval)
            return data
        except (ValueError,KeyError,TypeError,IndexError,ZeroDivisionError,AttributeError,OSError,EOFError,
                wave.Error,ET.ParseError,subprocess.SubprocessError,csv.Error) as err:
            record(id,file,node,method,'fail',str(err)[:380],interval)
            return None
    hashes=measure('manifest','receipt.json','handoff','归档 CRC、原计划与 SHA-256 对照',lambda:fingerprints(case,folder))
    if hashes and (hashes['mismatch'] or hashes['extra']):items[-1]['status']='fail'
    measure('csv','timeline.csv','handoff','CSV 与计划镜头顺序及半开帧区间',lambda:csv_check(folder,rows))
    measure('fcpxml','timeline.fcpxml','handoff','解析 FCPXML 资源、相对路径、帧率、时长及三条连接轨',lambda:xml_check(folder,rows))
    for row in rows:
        name=row['source'];shot=row['shot'];start=row['startFrame'];end=row['endExclusive']
        measure('clip/'+shot,name,'motion/'+shot,'ffprobe 逐帧计数和时长校验',lambda:av.media(folder/name,(end-start)//30,False),[start,end])
    meta=measure('streams',movie.name,'assembly','ffprobe 实际帧数、流参数、起点与精确时长',lambda:av.media(movie,duration,True))
    if meta and (not meta['primaries'] or not meta['transfer']):
        record('colour-tags',movie.name,'assembly','ffprobe 色彩元数据','warning','已声明 BT.709 矩阵。未完整声明色彩原色及传递特性，需复核输出色彩管理。')
    scan=measure('edges',movie.name,'review','FFmpeg 全片解码、首尾和近静帧筛查',lambda:av.scan(movie,duration,proof))
    if scan and (scan['darkRun']['count']>=15 or scan['nearStaticRun']['count']>=30):
        record('hold-frame',movie.name,'review','暗帧 ≥0.5 秒或近静止 ≥1 秒','warning',scan)
    tracks={}
    def stem(name):
        x=av.pcm(folder/(name+'.wav'),duration)
        stats=av.stats(x,32768)
        tracks[name]=x
        return stats
    for name in (*STEMS,'mix'):
        node='score' if name=='music' else 'mix'
        measure('wav/'+name,name+'.wav',node,'逐样本读取，PCM16 声道、采样、峰值及长度',lambda:stem(name))
    def recombine():
        check(len(tracks)==4,'缺少分轨，无法重构')
        error=int(np.max(np.abs(sum(tracks[k] for k in STEMS)-tracks['mix'])))
        check(error<=2,'分轨之和与混音不符')
        return dict(maxErrorPCM16=error)
    measure('sum','mix.wav','mix','三份 PCM16 分轨求和，允许 2 个量化单位的舍入差',recombine)
    measure('mix-level','mix.wav','mix','FFmpeg loudnorm 输入综合响度、真峰值及响度范围',lambda:av.levels(folder/'mix.wav'))
    encoded=measure('master-level',movie.name,'assembly','AAC 浮点解码、采样峰值、loudnorm 输入统计与混音相关性',
        lambda:av.encoded_audio(movie,duration,tracks.get('mix')))
    if encoded and encoded['dBTP']>=0:record('true-peak',movie.name,'mix','真峰值达到 0 dBTP','warning',encoded)
    cues=case['timings']
    def timing():
        check(wf.read(folder/'timings.json')==cues,'采样表与原包不同')
        for cue,s,row in zip(cues,plan['brief']['shots'],rows,strict=True):
            check(all(cue[k]==s[k] for k in ('id','en','zh')) and cue['until']==row['endExclusive']*1600,'文案或镜头时钟错位')
        return av.voice_windows(tracks['voice'],cues)
    measure('voice-windows','voice.wav + timings.json','mix','每句口播范围、有效非静音样本及镜尾余量',timing)
    en=measure('srt/en','English.srt','subtitles','逐句原文、无重叠、完整覆盖口播',lambda:av.srt(folder/'English.srt',cues,'en'))
    zh=measure('srt/zh','Chinese.srt','subtitles','逐句原文、无重叠、完整覆盖口播',lambda:av.srt(folder/'Chinese.srt',cues,'zh'))
    def synced():
        check(en and zh and en==zh,'两套 SRT 未同步或证据缺失')
        return av.ass_structure(folder/'Bilingual.ass',cues,en)
    ass=measure('ass','Bilingual.ass','subtitles','双 SRT 同步、ASS 原文与时标、固定锚点',synced)
    if ass:
        boxes=measure('safe-area','Bilingual.ass + '+movie.name,'subtitles','逐句中点渲染 ASS 遮罩。字形四边留 5%，亮字与成片亮区覆盖须 >94%',
                lambda:av.masks(folder,movie,en,proof))
        if boxes and any(x['topMarginBrightPixels']>=60 or x['bottomMarginBrightPixels']>=60 for x in boxes):
            sides='、'.join(name for key,name in [('topMarginBrightPixels','顶部'),('bottomMarginBrightPixels','底部')]
                            if any(x[key]>=60 for x in boxes))
            record('edge-graphics',movie.name,'motion/*','逐句中点统计上下 5% 内灰度超过 100 的像素，达到 60 个即提示复查',
                'warning',f'逐句抽帧在{sides} 5% 内检出非字幕图形，需按目标画幅复核遮挡。')
    else:record('safe-area','Bilingual.ass','subtitles','前置检查未通过','blocked','字幕输入不完整，不能验收字形范围')
    rightsReport=measure('provenance','plan.json + catalog.json','brief','核对素材、依赖、来源、用途、声线模型，仅限本机预览',lambda:rights(plan))
    failures=[x['id'] for x in items if x['status'] in ('fail','blocked')]
    warnings=[x['id'] for x in items if x['status']=='warning']
    return dict(topic=topic,zipSHA256=case['package'],plan=plan['id'],duration=duration,items=items,
        failures=failures,warnings=warnings,technical='fail' if failures else 'pass-with-notes' if warnings else 'pass',
        provenance='internal-only' if rightsReport else 'unverified',publicUse='blocked',platformAuthorization='not-granted',
        human={k:'pending' for k in ('listening','meaning','aesthetics','colour-management','resolve-import','rights-confirmation')},
        publishable=False,execution='offline-only')

def inspect(topic,root):
    with tempfile.TemporaryDirectory(dir=root) as work:
        case,folder=unpack(topic,Path(work))
        result=audit(case,folder,root/topic)
        wf.atomic(root/topic/'report.json',result)
        print(topic,result['technical'],result['failures'],result['warnings'],flush=True)
        return result
def main():
    with wf.exclusive(ROOT):
        for topic in TRUSTED:inspect(topic,ROOT)
if __name__=='__main__':main()
