"""Local timebase conversion, short PCM monitor and MP4 delivery."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from .desk_core import FPS, MAX_BYTES, SAMPLES, Segment, check, parts, play_media

BASE = Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]/'rc'


if getattr(sys,'frozen',False):
    DEMO = BASE/'demo'
else:
    from .paths import DEMO


def tool(name):
    file = BASE/'tools'/(name+'.exe')
    if not file.is_file() and not getattr(sys,'frozen',False):
        file = Path(shutil.which(name) or file)
    check(file.is_file(),f'缺少 {name}.exe，请完整解压便携包，或将 FFmpeg 完整版 bin 下的三个程序放入 tools 文件夹。')
    return file


def run(name,*args,timeout=1800):
    p = subprocess.run([tool(name),*args],capture_output=True,timeout=timeout,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode:
        raise ValueError(name+' 处理失败，检查文件是否完整及磁盘空间。\n'+p.stderr.decode('utf8','replace')[-280:])
    return p


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def local(path,ext):
    p=Path(path)
    check(not str(p).startswith('\\\\') and p.suffix.lower()==ext,'仅支持本地 '+ext+' 文件')
    p=p.resolve(strict=True)
    check(p.is_file() and not str(p).startswith('\\\\'),'请选择本地文件')
    return p


def probe(path):
    data=json.loads(run('ffprobe','-v','error','-protocol_whitelist','file','-show_format',
                        '-show_streams','-of','json',path,timeout=45).stdout)
    check('mp4' in data['format']['format_name'].split(','),'请选择 MP4 容器')
    streams=data['streams']
    video=next((s for s in streams if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic')),None)
    audio=next((s for s in streams if s['codec_type']=='audio'),None)
    check(video is not None,'文件没有视频画面')
    return video,audio,data['format']


def inspect(path):
    path=local(path,'.mp4')
    v,a,f=probe(path)
    seconds=float(v.get('duration',f.get('duration',0)))
    check(.034<=seconds<=86400,'单个素材须在 1 帧至 24 小时内')
    w,h=v['width'],v['height']
    for item in v.get('side_data_list',[]):
        if abs(item.get('rotation',0))%180==90:w,h=h,w
    return dict(path=str(path),sha=digest(path),frames=round(seconds*FPS),audio=bool(a),width=w,height=h)


def verify(src):
    check(digest(local(src['path'],'.mp4'))==src['sha'],'素材发生变更，请恢复原文件或重新导入')


def clock(n):
    n=int(n)
    return f'{n//108000:02}:{n//1800%60:02}:{n//30%60:02}:{n%30:02}'


def seek(src,n):
    return ['-protocol_whitelist','file','-ss',f'{n/FPS:.9f}','-i',src['path']]


def still(src,n,size=(512,288)):
    w,h=size
    return run('ffmpeg','-v','error','-nostdin',*seek(src,n),'-map','0:V:0','-frames:v','1',
               '-vf',f'scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:0x101820',
               '-c:v','png','-f','image2pipe','pipe:1',timeout=20).stdout


def shape(src):
    w,h=src['width'],src['height']
    ratio=min(1,1920/max(w,h),1080/min(w,h))
    return max(2,int(w*ratio/2)*2),max(2,int(h*ratio/2)*2)


def render(sources,spans,target,size,monitor=False):
    args=[]; filters=[]; labels=[]
    total=0
    w,h=size
    check(0<len(spans)<=64,'时间线支持 1–64 段，请分批导出')
    for i,(idx,start,end) in enumerate(spans):
        src=sources[idx]
        frames=end-start
        total+=frames
        check(0<=start<end<=src['frames'],'无效裁剪区间')
        args.extend(['-threads','2','-t',str((frames+6)/FPS),*seek(src,start)])
        filters.append(f'[{i}:V:0]fps=30:start_time=0,scale={w}:{h}:force_original_aspect_ratio=decrease:'
                       f'force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,'
                       f'tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames},setpts=N/(30*TB)[v{i}]')
        sound=f'[{i}:a:0]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,apad' if src['audio'] else 'anullsrc=r=48000:cl=stereo'
        filters.append(f'{sound},atrim=end_sample={frames*SAMPLES},asetpts=N/SR/TB[a{i}]')
        labels.append(f'[v{i}][a{i}]')
    filters.append(''.join(labels)+f'concat=n={len(labels)}:v=1:a=1[v][a]')
    encoding=['-qp','0','-preset','ultrafast','-c:a','pcm_s16le'] if monitor else [
        '-crf','16','-preset','veryfast','-c:a','aac','-b:a','192k']
    run('ffmpeg','-hide_banner','-v','error','-nostdin','-xerror',*args,'-filter_complex_threads','4',
        '-filter_complex',';'.join(filters),'-map','[v]','-map','[a]','-r','30','-c:v','libx264','-threads','6',
        *encoding,'-movflags','+faststart',target)
    v,a,_=probe(target)
    check(a and v['codec_name']=='h264' and v['avg_frame_rate']=='30/1' and (v['width'],v['height'])==size
          and int(v['nb_frames'])==total and a['channels']==2 and int(a['sample_rate'])==48000
          and abs(float(a['duration'])-total/FPS)<.035,'导出帧数或音轨不匹配')
    if monitor:
        check(a['codec_name']=='pcm_s16le' and int(a['duration_ts'])==total*SAMPLES and
              target.stat().st_size<=MAX_BYTES,'预览超出限制或声音长度异常，请缩短范围')
    else:
        check(a['codec_name']=='aac','音频编码异常')


def preview(sources,timeline,start,end,version):
    intervals=parts(timeline,start,end)
    spans=[(c['source'],c['a']+a,c['a']+b) for c,a,b in intervals]
    for i in {s[0] for s in spans}:verify(sources[i])
    with TemporaryDirectory() as td:
        path=Path(td)/'preview.mov'
        render(sources,spans,path,shape(sources[timeline[0]['clip']['source']]),True)
        return Segment(start,end,version,path.read_bytes())


def play(segment,src,volume=45):
    w,h=shape(src)
    k=min(800/w,540/h)
    return play_media(tool('ffplay'),segment,volume,(round(k*w),round(k*h)))


def export(sources,clips,target):
    target=Path(target).resolve()
    check(target.suffix.lower()=='.mp4' and not target.exists(),'请选择全新的 MP4 文件名，原文件不会被覆盖')
    spans=[(c['source'],c['a'],c['b']) for c in clips]
    for i in {c[0] for c in spans}:verify(sources[i])
    with TemporaryDirectory(dir=target.parent) as td:
        tmp=Path(td)/'movie.mp4'
        render(sources,spans,tmp,shape(sources[spans[0][0]]))
        for i in {c[0] for c in spans}:verify(sources[i])
        tmp.rename(target)
    return target


TIME=re.compile(r'(\d{1,3}):([0-5]\d):([0-5]\d)[,.](\d{3})')
def cues(path):
    path=local(path,'.srt')
    check(path.stat().st_size<=8*1024*1024,'字幕文件过大')
    def frame(s):
        match=TIME.fullmatch(s.strip())
        check(match,'字幕时间格式错误')
        h,m,t,ms=map(int,match.groups())
        return (h*3600+m*60+t)*FPS+round(ms*.03)
    result=[]
    for block in re.split(r'\n\s*\n',path.read_text('utf-8-sig').strip()):
        lines=block.strip().splitlines()
        if lines and lines[0].strip().isdigit():lines.pop(0)
        if not lines:continue
        check('-->' in lines[0] and len(lines)>1,'请使用 UTF-8 SRT 字幕')
        start,end=lines[0].split('-->',1)
        a,b=frame(start),frame(end)
        check(a<b,'字幕入出点不正确')
        result.append([a,b,' '.join(lines[1:])[:400]])
    check(result,'未找到可用字幕')
    return result


def index(src,path):
    verify(src)
    data=cues(path)
    check(any(a<src['frames'] for a,_,_ in data),'字幕时间超出原片')
    log=run('ffmpeg','-hide_banner','-nostdin',*seek(src,0),'-an','-vf',
            r"fps=5,scale=160:-2,select=gt(scene\,0.18),showinfo",'-f','null','-').stderr.decode('utf8','replace')
    marks={round(float(n)*FPS) for n in re.findall(r'pts_time:([0-9.]+)',log)}
    return dict(cues=data,cuts=sorted({0,src['frames'],*(n for n in marks if 0<n<src['frames'])}),
                srtSha=digest(path),sourceSha=src['sha'])


def recommend(src,idx,theme):
    tokens=list(dict.fromkeys(re.findall(r'-?\w+',theme.lower())))
    check(len(tokens)<=10,'最多 10 个检索词')
    terms=[w for w in tokens if not w.startswith('-')]
    avoid=[w[1:] for w in tokens if w.startswith('-')]
    check(terms and len(theme)<=120,'输入一个主题关键词，可用空格分隔多个词')
    check(idx and idx['sourceSha']==src['sha'],'请先给选中素材建立字幕索引')
    marks=idx['cuts']
    from bisect import bisect_right
    ranked=[]
    for a,b,text in idx['cues']:
        if a>=src['frames']:continue
        words=[w for w in terms if w in text.lower()]
        if not words:continue
        pos=bisect_right(marks,a)
        left,right=marks[pos-1:pos+1]
        n=min(18*FPS,src['frames'])
        lo,hi=(left,right) if right-left>=n and b<=right else (0,src['frames'])
        start=max(lo,min(hi-n,(a+min(b,src['frames'])-n)//2))
        ranked.append((-len(words),start,dict(a=start,b=start+n,quote=text,hit=a,words=words,scene=[left,right])))
    from bisect import bisect_left
    banned=sorted((a,b) for a,b,t in idx['cues'] if any(x in t.lower() for x in avoid))
    starts=[a for a,_ in banned]
    until=[0]
    for _,b in banned:until.append(max(until[-1],b))
    picks=[]
    for _,_,r in sorted(ranked,key=lambda t:t[:2]):
        if until[bisect_left(starts,r['b'])]>r['a']:continue
        r['rank']=len(picks)+1
        if not any(r['a']<p['b'] and p['a']<r['b'] for p in picks):picks.append(r)
        if len(picks)==12:break
    check(picks,'未命中字幕。请改用字幕中出现的词，或选择另一份 SRT。')
    return sorted(picks,key=lambda p:p['a'])
