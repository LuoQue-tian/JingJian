"""Read a fixed set of local Guide tracks; never execute content from a manifest."""
import json
from pathlib import Path
import shutil
import wave
from . import cut_media as media
from .desk_core import check

VIDEO=('scene.mp4','actor.mov','title.mov','En.mov','Zh.mov')
AUDIO=('voice.wav','music.wav','sfx.wav')
SIDECARS=('English.srt','Chinese.srt','Bilingual.ass')
TRACKS=VIDEO+AUDIO
VERSION='7147cbebce7261eb06bae1f4ffbc2006a48ec320509eb60dfc902b076051095f'
ATLAS='a0637d62e424ae52a1c8001e9b2bd1176c935ccb57d0ca851e36cd0dc71f83a9'


def require_file(folder,name):
    path=folder/name
    check(path.is_file() and not path.is_symlink() and path.resolve().parent==folder,'缺少本地分层素材 '+name)
    return path


def load(folder,expected=None):
    folder=Path(folder)
    check(not str(folder).startswith('\\\\'),'仅支持本机分层文件夹')
    folder=folder.resolve()
    path=require_file(folder,'layers.json')
    check(path.stat().st_size<65536,'分层记录过大')
    digest=media.digest(path)
    check(expected is None or digest==expected,'分层清单已经变更')
    meta=json.loads(path.read_text('utf8'))
    check(meta['format']=='jjlayers-1' and meta['version']==VERSION and meta['atlas']==ATLAS,'角色或图集版本不匹配')
    n=meta['frames']
    check(type(n) is int and 1<=n<=4800 and 1<=len(meta['cast'])<=8,'分层短片时长或镜数越界')
    check(set(meta['files'])==set(TRACKS+SIDECARS+('monitor.mp4',)),'轨道清单不完整')
    for name,sha in meta['files'].items():
        check(media.digest(require_file(folder,name))==sha,name+' 版本变化')
    for name in AUDIO:
        with wave.open(str(folder/name)) as wav:
            check((wav.getframerate(),wav.getnchannels(),wav.getnframes())==(48000,2,n*1600),name+' 音轨不同步')
    for name in VIDEO:
        raw=media.run('ffprobe','-v','error','-protocol_whitelist','file','-show_streams','-of','json',folder/name).stdout
        streams=json.loads(raw)['streams']
        v=streams[0]
        check(len(streams)==1 and v['codec_type']=='video' and v['avg_frame_rate']==v['r_frame_rate']=='30/1'
              and int(v['nb_frames'])==n and (v['width'],v['height']) in ((720,1280),(1080,1920))
              and (name==VIDEO[0] or v['pix_fmt'].startswith('yuva')),name+' 帧率、透明度或时长不匹配')
    check(media.digest(path)==digest,'分层记录正被修改')
    return digest,meta


def open_project(folder,expected=None):
    from .cut_project import Project
    from .native_review import DEFAULT
    digest,meta=load(folder,expected)
    src=media.inspect(Path(folder)/'monitor.mp4')
    check(src['sha']==meta['files']['monitor.mp4'] and src['frames']==meta['frames'],'原剪与分层版本不符')
    p=Project(edit=True,export=True)
    p.sources=[dict(src,layers=digest)]
    a=0
    for j,s in enumerate(meta['cast'],1):
        check(s['actor']=='character.guide@1' and s['style']=='meadow@1' and s['look'] in ('amber@1','jade@1')
              and s['pose'] in ('rest','wave','nod','off') and s['id']==f's{j:02}' and
              type(s['end']) is int and a<s['end']<=src['frames'],'角色、姿态或切点不匹配')
        p.rows.append(dict(source=0,a=a,b=s['end'],review=dict(DEFAULT,role='向导' if s['pose']!='off' else '')))
        a=s['end']
    check(a==src['frames'],'尾镜不完整')
    return p


def copy_to(sources,rows,job):
    if not any('layers' in sources[c['source']] for c in rows):return None
    check(len({c['source'] for c in rows})==1,'暂不支持分层镜头与不同素材混发，请单独建工程')
    src=sources[rows[0]['source']]
    folder=Path(src['path']).parent
    digest,meta=load(folder,src['layers'])
    check(meta['files']['monitor.mp4']==src['sha'],'分层不对应当前原剪')
    for name in TRACKS+SIDECARS+('layers.json',):
        shutil.copyfile(folder/name,job/name)
        check(media.digest(job/name)==(digest if name=='layers.json' else meta['files'][name]),'复制期间轨道发生变化')
    return digest


def check_job(job,sources,rows,info):
    src=sources[rows[0]['source']]
    digest=info.get('layers')
    check(all(sources[c['source']].get('layers')==digest for c in rows),'原剪与分层任务不能混用')
    if not digest:return
    check(media.digest(job/'layers.json')==digest,'分层交接清单有变化')
    _,meta=load(Path(src['path']).parent,digest)
    for name in TRACKS+SIDECARS:
        check(media.digest(require_file(job,name))==meta['files'][name],name+' 交接副本有变化')


def check_tracks(data,rows):
    for kind,names in [('Video',VIDEO),('Audio',AUDIO)]:
        tracks=[t for t in data['tracks']['children'] if t['kind']==kind]
        check(len(tracks)==len(names),'达芬奇轨道数错误')
        # Resolve exports topmost video track first. Match by media, not track order.
        found=set()
        for track in tracks:
            clips=track['children']
            check(len(clips)==len(rows),'分层镜头数或间隙不符')
            name=clips[0]['name']
            check(name in names and name not in found,'缺失或重复的分层轨道')
            found.add(name)
            for c,clip in zip(rows,clips):
                r=clip['source_range']
                def frames(t):return t['value']*30/t['rate']
                check(clip['name']==name and clip['enabled'] and
                      abs(frames(r['start_time'])-c['a'])<.001 and
                      abs(frames(r['duration'])-c['b']+c['a'])<.001,'分层切点不匹配 '+name)


def headroom(src,clip):
    """Conservative uniform zoom bound from per-frame alpha, in a 320-row proxy."""
    folder=Path(src['path']).parent
    manifest=require_file(folder,'layers.json')
    check(media.digest(manifest)==src['layers'],'分层清单变化，请重新导入')
    hashes=json.loads(manifest.read_text('utf8'))['files']
    count=clip['b']-clip['a']
    check(0<count<=600,'请先选中 20 秒内的镜头')
    def band(name):
        f=require_file(folder,name)
        check(media.digest(f)==hashes[name],'透明层发生变化')
        data=media.run('ffmpeg','-v','error','-nostdin','-protocol_whitelist','file','-ss',
                       f"{clip['a']/30:.9f}",'-i',f,'-frames:v',str(count),
                       '-vf','alphaextract,scale=180:320:flags=area,crop=180:60:0:0,format=gray',
                       '-f','rawvideo','pipe:1',timeout=120).stdout
        check(len(data)==count*10800,'无法读取角色和标题透明度')
        return data
    a,b=band('actor.mov'),band('title.mov')
    limit=115
    gap=60
    for start in range(0,len(a),10800):
        head=next((y for y in range(60) if max(a[start+y*180:start+(y+1)*180])>110),60)
        title=next((y+1 for y in reversed(range(60)) if max(b[start+y*180:start+(y+1)*180])>110),0)
        if not title or head==60:continue
        gap=min(gap,head-title)
        # Reserve at least 5 rows (30 pixels in 1080 x 1920) above the character.
        limit=min(limit,max(100,100*(160-title-5)//(160-head)))
    return limit,gap*6
