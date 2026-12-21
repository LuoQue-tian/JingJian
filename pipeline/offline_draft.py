"""G2. Build local-only editorial drafts from the two sealed G1 cases.
No imports from renderers, release packages, networks, account or queue adapters.
"""
import hashlib,json,math,os,tempfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE=Path(__file__).resolve().parent
G1=HERE/'master-work'
ROOT=HERE/'rehearsal-work'
SEAL='9493ce573168fb0d395b686fdc303ce636f6f00f632dc334d9f58b92c0ef5eae'
TOPICS=('Resilient','Intermittent')
# Transcribed exclusively from the four G1 subtitle samples for each topic.
# No text is emitted as SRT unless the reconstructed file matches its G1 digest.
LINES={
'Resilient':[
('A storm bends the branch. What happens next?','风暴压弯了树枝，接下来呢？'),
('It springs back. That is what resilient means.','它弹了回来。这就是 resilient。'),
('The Latin roots mean back and jump. Think of bouncing back.','拉丁词根意为“向后”和“跳”。'),
('She recovered after a setback. She was resilient.','经历挫折后，她重新振作。')],
'Intermittent':[
('The signal appears, disappears, then returns.','信号出现、消失，又回来了。'),
('It is intermittent. It starts and stops.','intermittent 表示时断时续。'),
('Inter means between. Notice the gaps between pulses.','inter 表示在……之间，观察脉冲的间隔。'),
('Rain comes and goes all day. Intermittent rain.','雨下一阵停一阵，叫 intermittent rain。')]}
COPY={
'Resilient':('Resilient｜树枝弯了，为什么还能弹回来？',
 '风压弯了树枝，风停后它又弹了回来。用这个动作记住 resilient，再听一句形容人走出挫折的英文例句。','Bend or break?','重新振作'),
'Intermittent':('Intermittent｜雨下一阵停一阵，英语怎么说？',
 '信号出现、消失，又回来了。留意两次脉冲之间的空隙，用 intermittent rain 记住“时断时续”。','Here. Gone. Back.','时断时续')}
PENDING={'aesthetics':'构图、配色、运动及衔接盲评','colour-management':'色彩管理与页脚遮挡',
         'listening':'发音、重音与混音听感','meaning':'英文语义与译文','resolve-import':'达芬奇独立工程导入及重连',
         'rights-confirmation':'对外用途与权利凭据'}
class Halt(ValueError):pass
def require(ok,why):
    if not ok:raise Halt(why)
def encode(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':'))
def sha(b):return hashlib.sha256(b).hexdigest()
def key(v):return sha(encode(v).encode('utf8'))
def dump(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf8')
def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as stream:
        stream.write(data);stream.flush();os.fsync(stream.fileno())
    os.replace(stream.name,path)
def pinned(root,name,digest,kind='G1 证据'):
    p=root/name
    require(p.resolve().is_relative_to(root.resolve()),'证据路径越界')
    require(p.is_file(),'缺失'+kind+' '+name)
    raw=p.read_bytes()
    require(sha(raw)==digest,kind+'错版 '+name)
    return raw
def evidence(topic,root=G1):
    require(topic in TOPICS,'未登记的选题')
    seal=json.loads(pinned(root,'verification/final.json',SEAL))
    entry=seal['topics'][topic]
    files={topic+'/'+name:seal['evidence'][topic+'/'+name] for name in ('report.json','edges.jpg','captions.jpg')}
    blobs={k:pinned(root,k,h) for k,h in files.items()}
    report=json.loads(blobs[topic+'/report.json'])
    require(report['topic']==topic and entry['zip']==report['zipSHA256'] and entry['report']==files[topic+'/report.json'],'选题或版本错配')
    require(report['publicUse']==entry['publicUse']=='blocked' and report['publishable'] is entry['publishable'] is False
            and report['platformAuthorization']=='not-granted' and report['execution']=='offline-only','授权边界发生变化')
    require(report['human']==entry['human']=={k:'pending' for k in PENDING},'人工状态变更，需独立复核')
    require(report['technical']=='pass-with-notes' and not report['failures'] and
            report['warnings']==entry['warnings']==['colour-tags','edge-graphics'],'需要重新核对技术状态')
    return report,dict(seal=SEAL,files=files,zip=entry['zip'],plan=report['plan'])
def stamp(ms):
    require(type(ms)==int and ms>=0,'无效时码')
    sec,rem=divmod(ms,1000);minute,s=divmod(sec,60);hr,m=divmod(minute,60)
    return f'{hr:02}:{m:02}:{s:02},{rem:03}'
def subtitles(topic,lang,rows,digest):
    blocks=[]
    for i,(row,line) in enumerate(zip(rows,LINES[topic],strict=True),1):
        blocks.append(f"{i}\n{stamp(row['startMs'])} --> {stamp(row['endMs'])}\n"+line[lang]+'\n')
    raw='\n'.join(blocks).replace('\n','\r\n').encode('utf8')
    require(sha(raw)==digest,'字幕重建与 G1 文件指纹不同 '+topic+' '+str(lang))
    return raw
def cover(topic):
    # Standalone typographic SVG. No imported pictures, fonts or links.
    warm=topic=='Resilient'
    hue='#91e5c3' if warm else '#96d8fa'
    accent='#ffc680'
    name=topic.lower()
    _,_,line,meaning=COPY[topic]
    parts=['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">',
      '<defs><radialGradient id="sky" cy="44%" r="64%"><stop stop-color="'+('#1b5146' if warm else '#163f63')+'"/><stop offset="1" stop-color="#07131e"/></radialGradient></defs>',
      '<rect width="1080" height="1920" fill="url(#sky)"/>']
    def label(s,y,size,fill,spacing=0,italic=False):
        face='Georgia,serif' if italic else 'Arial,Microsoft YaHei,sans-serif'
        parts.append(f'<text x="540" y="{y}" fill="{fill}" font-size="{size}" text-anchor="middle" letter-spacing="{spacing}" font-family="{face}" font-style="{"italic" if italic else "normal"}">{escape(s)}</text>')
    label('R O O T   S T O R I E S',164,26,hue,5)
    parts.append('<path d="M100 212H980 M100 1670H980" stroke="#638580"/><path d="M522 212l18 -9 18 9 -18 9z" fill="#ffc680"/>')
    label(line,375,63,'#fff0cc',0,True)
    for r in [315,331,415]:
        parts.append(f'<circle cx="540" cy="840" r="{r}" fill="none" stroke="{hue}" stroke-width="1.7" stroke-opacity=".28" stroke-dasharray="3 12"/>')
    if warm:
        parts.append('<path d="M150 1030 Q400 620 906 742" stroke="#dba766" stroke-width="8" fill="none"/>')
        for i in range(1,12):
            t=i/12
            x=150*(1-t)**2+800*t*(1-t)+906*t*t;y=1030*(1-t)**2+1240*t*(1-t)+742*t*t
            for sign in (-1,1):
                a=math.degrees(math.atan2(-820+1064*t,500+512*t))+sign*(36+8*math.sin(i))
                parts.append(f'<g transform="translate({x:.2f} {y:.2f}) rotate({a:.1f}) scale({1.16-t*.4:.2f})"><path d="M0 0Q55 -56 117 0Q58 36 0 0" fill="{hue if sign>0 else "#68af94"}"/><path d="M0 0L99 -2" stroke="#23544c" stroke-width="2"/></g>')
        parts.append('<path d="M236 1045Q524 1220 853 907" fill="none" stroke="#ffc680" stroke-width="3" stroke-dasharray="6 12"/>')
    else:
        for j in range(101):
            x=120+j*8.4
            h=4+math.exp(-((j-50)/19)**2)*190*(.43+.57*math.sin(j*1.3)**2)
            fill=accent if 40<j<60 else hue
            parts.append(f'<path d="M{x:.2f} {840-h:.2f}v{2*h:.2f}" stroke="{fill}" stroke-width="4" stroke-linecap="round"/>')
    label(name,1372,176 if warm else 145,'#fff0cc',-2,True)
    label(meaning,1504,52,hue,12)
    label('VOCABULARY     /     '+('03' if warm else '04'),1754,25,accent,5)
    return ('\n'.join(parts)+'\n</svg>').encode('utf8')
def draft(topic,source=G1,title=None):
    report,origin=evidence(topic,source)
    items={x['id']:x['detail'] for x in report['items']}
    files=items['manifest']['files']
    require(all(x['expected']==x['observed'] for x in files.values()),'交付指纹不一致')
    name,desc,_,_=COPY[topic]
    if title is not None:
        require(type(title)==str and title.strip() and title.isprintable() and len(title)<=96,'标题无效')
        name=title.strip()
    subs={}
    for i,(lang,file) in enumerate([('en','English.srt'),('zh','Chinese.srt')]):
        subs[file]=subtitles(topic,i,items['srt/'+lang],files[file]['expected'])
    subs['Cover.svg']=cover(topic)
    video=topic+'.mp4'
    gates={
        'technical':dict(status=report['technical'],passed=sum(x['status']=='pass' for x in report['items']),
                  warnings=[dict(code=k,reason=items[k]) for k in report['warnings']],streams=items['streams'],
                  levels=items['master-level'],subtitleSafety='G1 逐句中点已核对，画内页脚单独复核'),
        'human':dict(status='pending',items=[dict(id=k,label=PENDING[k],status=v) for k,v in report['human'].items()]),
        'rights':dict(status=report['publicUse'],scope=items['provenance']['scope'],
              missing=items['provenance']['missing'],assets=[dict(id=x['id'],scope=x['scope'],record=x['recordHash']) for x in items['provenance']['assets']],
              cover='新排版与字体用途另待核实'),
        'authorization':dict(status=report['platformAuthorization'],platform=None,account=None,authorizedTitle=None,
              approvedHash=None,permission=None,liveReceipt=None),
        'materials':dict(status='references-only',video='仅保留 G1 所记文件名和摘要，不含视频文件',
              cover='排版候选，未确认对外使用',captions='由 G1 抽帧与时码复原，与 G1 文件摘要一致')}
    body=dict(format='g2-offline-1',topic=topic,title=name,description=desc,source=origin,duration=report['duration'],
        video=dict(file=video,sha256=files[video]['observed'],included=False),
        attachments={k:dict(file=k,sha256=sha(raw),bytes=len(raw)) for k,raw in subs.items()},
        gates=gates,externalUse='blocked',publishable=False,mode='local-rehearsal',costFen=0)
    return dict(body,id=key(body)),subs

if __name__=='__main__':
    for k in TOPICS:print(k,draft(k)[0]['id'])
