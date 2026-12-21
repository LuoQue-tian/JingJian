"""G1 offline A/V measurements for pinned F2 packages, never edit the input."""
from pathlib import Path
import json,math,re,subprocess,wave
from fractions import Fraction
import numpy as np
from . import picture as pic,voiceflow as wf
from .executor import check

RATE=48000
def ff(cwd,*args,level='error'):
    return subprocess.run([pic.FF,'-nostdin','-hide_banner','-v',level,'-xerror',*args],
        cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=160,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
def probe(path):
    raw=subprocess.check_output([pic.PROBE,'-v','error','-count_frames','-show_format','-show_streams',
        '-of','json',path],timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return json.loads(raw)
def media(path,seconds,master):
    p=probe(path)
    streams=p['streams']
    v=[s for s in streams if s['codec_type']=='video']
    a=[s for s in streams if s['codec_type']=='audio']
    check('mp4' in p['format']['format_name'].split(',') and p['format']['tags']['major_brand']=='isom','MP4 container')
    check(len(v)==1 and len(a)==int(master) and len(streams)==1+int(master),'音视频轨道缺失或多余')
    v=v[0]
    size=(1080,1920) if master else (720,1280)
    check(v['codec_name']=='h264' and (v['width'],v['height'])==size and v['pix_fmt']=='yuv420p','编码、画幅或像素格式异常')
    check(Fraction(v['avg_frame_rate'])==Fraction(v['r_frame_rate'])==30 and int(v['nb_read_frames'])==seconds*30,'帧率或实际帧数异常')
    check(all(Fraction(s['start_time'])==0 and Fraction(s['time_base'])*int(s['duration_ts'])==seconds for s in streams),'流起点或时长异常')
    if master:
        check(a[0]['codec_name']=='aac' and a[0]['channels']==2 and int(a[0]['sample_rate'])==RATE,'AAC 或采样率异常')
        check(v.get('color_space')=='bt709','色彩矩阵异常')
    return dict(container=p['format']['tags']['major_brand'],codec=v['codec_name'],width=v['width'],height=v['height'],
            frames=int(v['nb_read_frames']),fps=v['avg_frame_rate'],pixelFormat=v['pix_fmt'],
            matrix=v.get('color_space'),primaries=v.get('color_primaries'),transfer=v.get('color_transfer'),range=v.get('color_range'),
            audio=[dict(codec=x['codec_name'],channels=x['channels'],rate=int(x['sample_rate']),duration=float(x['duration'])) for x in a])
def select(frames):
    return 'select='+'+'.join('eq(n\\,'+str(i)+')' for i in frames)
def longest(values):
    longest=now=0;start=None
    for i,v in enumerate(values):
        now=now+1 if v else 0
        if now>longest:longest=now;start=i-now+1
    return dict(first=start,count=longest)
def scan(path,seconds,proof):
    size=seconds*30
    result=ff(path.parent,'-i',path,'-map','0:v','-vf','scale=180:320:flags=area,format=gray',
        '-fps_mode','passthrough','-f','rawvideo','pipe:1')
    data=np.frombuffer(result.stdout,'uint8').reshape((-1,320,180))
    check(len(data)==size,'完整解码帧数不匹配')
    dark=longest(data.max(axis=(1,2))<=36)
    freeze=longest([np.abs(data[i].astype('int16')-data[i-1]).mean()<.015 for i in range(1,size)])
    marks=[0,15,size-16,size-1]
    edge=[dict(frame=i,mean=round(float(data[i].mean()),2),peak=int(data[i].max()),std=round(float(data[i].std()),2)) for i in marks]
    if proof:
        ff(path.parent,'-y','-i',path,'-vf',select(marks)+',scale=270:480,tile=4x1',
           '-frames:v','1','-q:v','2',proof/'edges.jpg')
    check(edge[1]['peak']>75 and edge[2]['peak']>75,'首尾内侧抽帧未检出有效内容')
    return dict(edges=edge,darkRun=dark,nearStaticRun=freeze,decodedFrames=size,
        method='全片 180×320 灰度扫描。暗帧最大亮度 ≤36，近静止相邻帧平均绝对差 <0.015。首尾各取边界和内侧 15 帧。')

def db(value):return round(20*math.log10(max(value,1e-12)),3)
def pcm(path,seconds):
    with wave.open(str(path)) as w:
        check(w.getparams()[:4]==(2,2,RATE,seconds*RATE) and w.getcomptype()=='NONE','WAV 必须为全长 48 kHz 双声道 PCM16')
        x=np.frombuffer(w.readframes(w.getnframes()),'<i2').astype('int32').reshape(-1,2)
    check(len(x)==seconds*RATE,'音轨截断')
    return x
def stats(x,scale):
    peak=float(np.max(np.abs(x)))/scale
    check(0<peak<1 and np.isfinite(peak),'静音、无效电平或采样削波')
    return dict(samplePeakDBFS=db(peak),peakSample=int(np.argmax(np.abs(x))//2),samples=len(x))
def levels(path):
    raw=ff(path.parent,'-i',path,'-vn','-af','loudnorm=I=-18:LRA=9:TP=-1:print_format=json',
           '-f','null','-',level='info').stderr.decode('utf8','replace')
    values=json.loads(raw[raw.rindex('{'):raw.rindex('}')+1])
    # Only input statistics, no gain or normalization written to the file.
    out={k:float(values[key]) for k,key in [('LUFS','input_i'),('dBTP','input_tp'),('LRA','input_lra')]}
    check(all(math.isfinite(x) for x in out.values()),'无有效响度读数')
    return out
def encoded_audio(path,seconds,mix):
    y=np.frombuffer(ff(path.parent,'-i',path,'-map','0:a:0','-f','f32le','pipe:1').stdout,'<f4').reshape(-1,2)
    n=seconds*RATE
    check(n<=len(y)<n+1024,'AAC 采样长度异常')
    statsOut=stats(y[:n],1.)
    statsOut.update(levels(path),codecPadding=len(y)-n)
    if mix is not None:
        correlation=float(np.corrcoef(y[:n].reshape(-1),mix.reshape(-1))[0,1])
        check(correlation>.98,'成片与混音分轨未对齐')
        statsOut.update(correlation=round(correlation,6))
    return statsOut
def voice_windows(x,cues):
    out=[];start=0
    for c in cues:
        a,z,end=c['start'],c['stop'],c['until']
        check(start<=a<z<=end<=len(x),'旁白时间越界')
        check(not np.any(x[start:a]) and not np.any(x[z:end]),'旁白越出预定窗口')
        hits=np.flatnonzero(np.max(np.abs(x[a:z]),axis=1)>32)
        check(hits.size>RATE*.15,'该句没有足够的非静音样本')
        out.append(dict(shot=c['id'],firstSample=a+int(hits[0]),lastSample=a+int(hits[-1]),
                        tailRoomMs=round((end-a-int(hits[-1])-1)/48,2)))
        start=end
    check(start==len(x),'口播时间表不全')
    return out

def millis(stamp,ass=False):
    m=re.fullmatch(r'(\d+):([0-5]\d):([0-5]\d)'+(r'\.(\d{2})' if ass else r',(\d{3})'),stamp)
    check(m,'字幕时码格式错误')
    h,minute,s,f=map(int,m.groups())
    return (h*3600+minute*60+s)*1000+f*(10 if ass else 1)
def srt(path,cues,language):
    blocks=re.split(r'\n[ \t]*\n',path.read_text('utf-8-sig').strip())
    check(len(blocks)==len(cues),'条数不符')
    rows=[];previous=0;edge=0
    for index,(block,c) in enumerate(zip(blocks,cues),1):
        lines=block.splitlines()
        check(len(lines)>=3 and lines[0]==str(index) and '\n'.join(lines[2:])==c[language],c['id']+' 文案不符')
        a,b=map(millis,lines[1].split(' --> '))
        check(max(edge,previous*48)<=a*48<=c['start']<c['stop']<=b*48<=c['until'],c['id']+' 字幕未覆盖口播或越过切点')
        edge=c['until'];previous=b
        rows.append(dict(shot=c['id'],startMs=a,endMs=b,speechStart=c['start'],speechStop=c['stop']))
    return rows

def ass_structure(path,cues,reference):
    groups={};content=path.read_text('utf-8-sig')
    check('PlayResX: 1080' in content and 'PlayResY: 1920' in content,'ASS 画幅不符')
    for row in content.splitlines():
        if not row.startswith('Dialogue:'):continue
        fields=row.split(',',9);key=(millis(fields[1],True),millis(fields[2],True))
        style=fields[3]
        check(style in ('En','Zh'),'未知样式')
        m=re.fullmatch(r'\{\\pos\((\d+),(\d+)\)\\fs(\d+)\\fad\(\d+,\d+\)\}([^{}]+)',fields[9])
        check(m,'不是当前固定位置的字幕样式')
        x,y,size=map(int,m.groups()[:3])
        check(54<=x<1026 and 96<=y<1824 and size>0,'ASS 锚点越出内部 5% 安全区')
        groups.setdefault(key,{'En':[],'Zh':[]})[style].append(m[4])
    check(len(groups)==len(cues),'ASS 缺句或额外时段')
    for (clock,lines),c,t in zip(sorted(groups.items()),cues,reference,strict=True):
        check(abs(clock[0]-t['startMs'])<=6 and abs(clock[1]-t['endMs'])<=6,c['id']+' ASS 与 SRT 未对齐')
        check(' '.join(lines['En'])==c['en'] and ''.join(lines['Zh'])==c['zh'],c['id']+' ASS 文案不符')
    return dict(groups=len(groups),toleranceMs=6)
def masks(folder,movie,rows,proof):
    frames=[round((row['startMs']+row['endMs'])*.015) for row in rows]
    selectors=select(frames)
    args=('-fps_mode','passthrough','-frames:v',str(len(rows)),'-f','rawvideo','pipe:1')
    raw=ff(folder,'-f','lavfi','-i','color=black:s=1080x1920:r=30:d=25','-vf',
           selectors+',ass=Bilingual.ass,format=gray',*args).stdout
    pixels=ff(folder,'-i',movie,'-vf',selectors+',format=gray',*args).stdout
    glyph=np.frombuffer(raw,'uint8').reshape(len(rows),1920,1080)
    ref=np.frombuffer(pixels,'uint8').reshape(glyph.shape)
    out=[]
    for i,m in enumerate(glyph):
        ys,xs=np.where(m>32)
        check(xs.size>500,'字幕未渲染')
        box=[int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)]
        check(box[0]>=54 and box[1]>=96 and box[2]<=1026 and box[3]<=1824,rows[i]['shot']+' 字形超出 5% 边距 '+str(box))
        match=float((ref[i][m>150]>110).mean())
        check(match>.94,rows[i]['shot']+' 字幕与成片不一致')
        out.append(dict(shot=rows[i]['shot'],frame=frames[i],bbox=box,brightCoverage=round(match,5),
                   topMarginBrightPixels=int((ref[i,:96]>100).sum()),bottomMarginBrightPixels=int((ref[i,-96:]>100).sum())))
    if proof:
        ff(folder,'-y','-i',movie,'-vf',selectors+',drawbox=x=54:y=96:w=972:h=1728:c=yellow@0.75:t=3,crop=1080:540:0:1380,scale=648:324,tile=2x2',
            '-frames:v','1','-q:v','2',proof/'captions.jpg')
    return out
