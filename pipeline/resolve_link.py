"""Small fixed-command Windows adapter for the reviewed Resolve Lua bridge."""
import hashlib
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path
from contextlib import contextmanager

BASE=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]/'rc'
NAME='JingJian MCP.lua'
HASH='4f831722d6c77c79df748fd1b10f4e6781ba1b2bb5ca020eb5c22d6441c695d7'
HEADER=b'-- JingJian MCP managed bridge v1\n'
ACTIONS={'resolve_status':1,'audit_tracks':2,'render_status':3,'list_shots':4,'focus_shot':5,'disconnect':7}
ANCHORS=('start','middle','end')
START='请在达芬奇的本地 JJ_ 工程打开 B_Review，再点「工作区 → 脚本 → JingJian MCP」。'
FUSION=Path(os.environ.get('APPDATA',''))/'Blackmagic Design/DaVinci Resolve/Support/Fusion'
ROOT=Path(os.environ.get('LOCALAPPDATA',''))/'JingJian/ResolveBridge'


def install():
    template=(BASE/'resolve'/NAME).read_bytes().replace(b'\r\n',b'\n')
    if hashlib.sha256(template).hexdigest()!=HASH:raise ValueError('分发脚本校验失败')
    if not ROOT.is_absolute() or not FUSION.is_absolute() or str(ROOT).startswith('\\\\'):raise ValueError('需要本机 Windows 用户目录')
    menu=FUSION/'Scripts/Utility'
    menu.mkdir(parents=True,exist_ok=True)
    ROOT.mkdir(parents=True,exist_ok=True)
    if ROOT.is_symlink() or ROOT.resolve()!=ROOT.absolute():raise ValueError('请使用本机普通目录')
    target=menu/NAME
    if target.is_symlink() or (target.exists() and not target.read_bytes().startswith(HEADER)):
        raise ValueError('已保留其他同名脚本')
    raw='"'+''.join('\\%03d'%b for b in ROOT.as_posix().encode('utf8'))+'"'
    temp=menu/(secrets.token_hex(10)+'.tmp')
    with temp.open('xb') as f:f.write(template.replace(b'@@JJ_ROOT@@',raw.encode('ascii')))
    os.replace(temp,target)
    return str(target)


def session():
    if not ROOT.is_absolute() or str(ROOT).startswith('\\\\') or ROOT.resolve()!=ROOT.absolute():
        raise ValueError(START)
    files=[p for p in ROOT.glob('hello-*.otio') if not p.is_symlink()
           and re.fullmatch(r'hello-[a-zA-Z0-9]{8,40}\.otio',p.name)]
    if not files:raise ValueError(START)
    last=max(files,key=lambda p:p.stat().st_mtime_ns)
    sid=last.stem[6:]
    if (ROOT/sid/'closed').exists():raise ValueError(START)
    return sid


def frame(r):
    n=r['value']*30/r['rate']
    if abs(n-round(n))>.001:raise ValueError('时间码非整帧')
    return round(n)


def snapshot(data):
    container=data['tracks']
    if data['global_start_time']['rate']!=30:raise ValueError('只支持 30fps 时间线')
    markers={frame(m['marked_range']['start_time']):m['name'] for m in container.get('markers',[])}
    tracks,shots=[],[]
    counts={'video':0,'audio':0}
    for t in container['children']:
        kind=t['kind'].lower()
        if kind not in counts:continue
        counts[kind]+=1
        row=dict(kind=kind,index=counts[kind],name=t['name'],enabled=t.get('enabled'),items=[])
        tracks.append(row)
        a=0
        for c in t['children']:
            q=c['source_range']
            b=a+frame(q['duration'])
            if c['OTIO_SCHEMA'].startswith('Clip.'):
                row['items'].append(dict(a=a,b=b,source=frame(q['start_time']),enabled=c.get('enabled')))
                if kind=='video' and counts[kind]==1:
                    i=len(shots)+1
                    mark=re.fullmatch(rf'S{i} / (still|push|pull|focus) ([0-9]{{1,3}})%',markers.get(a,''))
                    s=dict(index=i,a=a,b=b)
                    if mark:s.update(motion=mark[1],zoom=int(mark[2]))
                    shots.append(s)
            elif not c['OTIO_SCHEMA'].startswith('Gap.'):raise ValueError('此时间线含未支持的转场或嵌套')
            a=b
    return dict(**counts,tracks=tracks,shots=shots)


def unpack(path,prefix,name,shot,anchor):
    if path.is_symlink() or path.stat().st_size>16*1024*1024:raise ValueError('回执文件异常')
    m=re.fullmatch(re.escape(prefix)+r'(ok|seek)_([a-fA-F0-9]{10})_([0-9]{8})_([0-9]+)_([0-9.]+)_([a-zA-Z]+)_([01])_(none|unknown|[0-9]+x[a-zA-Z]+x-?[0-9]+)\.otio',path.name)
    if not m:raise ValueError('回执与请求不匹配')
    state,project,tc,frames,version,page,running,job=m.groups()
    if state=='seek':raise ValueError('定位被拒绝，请在剪辑页停止渲染，并选择带标记的有效镜头')
    if name=='disconnect':return {'state':'stopped'}
    data=json.loads(path.read_bytes())
    info=snapshot(data)
    clock=[int(tc[i:i+2]) for i in range(0,8,2)]
    f=((clock[0]*60+clock[1])*60+clock[2])*30+clock[3]-frame(data['global_start_time'])
    info.update(project='JJ_'+project,timeline='B_Review',page=page,rendering=running=='1',
                version=version,frames=int(frames),fps=30,timecode=':'.join(tc[i:i+2] for i in range(0,8,2)),frame=f)
    if name=='focus_shot':
        if shot>len(info['shots']):raise ValueError('回执缺少镜头')
        c=info['shots'][shot-1]
        target={'start':c['a'],'middle':(c['a']+c['b']-1)//2,'end':c['b']-1}[anchor]
        if f!=target or 'motion' not in c:raise ValueError('播放头回读与标记不符')
    if name!='audit_tracks':info.pop('tracks')
    if name not in ('list_shots','focus_shot'):info.pop('shots')
    if name=='render_status':
        info['jobs']=[]
        info['job_count']=None if job=='unknown' else 0
        if job not in ('none','unknown'):
            count,status,percent=job.split('x')
            info['job_count']=int(count)
            info['jobs']=[dict(status=status,percent=int(percent))]
    return info


@contextmanager
def locked(directory):
    import msvcrt
    directory.mkdir(exist_ok=True)
    if directory.resolve()!=directory.absolute():raise ValueError('会话目录不安全')
    with (directory/'lock').open('a+b') as lock:
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise ValueError('另一个审片请求正在执行') from None
        try:yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


def request(name,shot=None,anchor=None,timeout=6):
    if name not in ACTIONS:raise ValueError('未开放此操作')
    if name=='focus_shot':
        if type(shot) is not int or not 1<=shot<=64 or anchor not in ANCHORS:raise ValueError('请指定有效镜号和位置')
    elif shot is not None or anchor is not None:raise ValueError('多余参数')
    sid=session()
    directory=ROOT/sid
    op=ACTIONS[name]
    with locked(directory):
        ready=directory/'ready'
        ready.unlink(missing_ok=True)
        nonce=secrets.randbelow(2**24-1)+1
        while any(directory.glob(f'r{nonce}-*.otio')):nonce=nonce%(2**24-1)+1
        prefix=f'r{nonce}-{op}-'
        for flag,number,bits in [('r',nonce,24),('o',op,3),('s',shot or 0,7),
                                   ('a',1+ANCHORS.index(anchor) if anchor else 0,2)]:
            for bit in range(bits):
                path=directory/(flag+str(bit))
                if path.is_symlink():raise ValueError('无效信号路径')
                if number & (1<<bit):path.touch()
                else:path.unlink(missing_ok=True)
        ready.touch()
        end=time.monotonic()+timeout
        try:
            while time.monotonic()<end:
                path=next(directory.glob(prefix+'*.otio'),None)
                if path:
                    try:reply=unpack(path,prefix,name,shot,anchor)
                    except (json.JSONDecodeError,PermissionError):pass
                    else:
                        if name=='disconnect':(directory/'closed').touch()
                        return reply
                time.sleep(.09)
            raise ValueError('未收到新回执，操作未确认。'+START)
        finally:
            ready.unlink(missing_ok=True)
            for p in directory.glob(prefix+'*.otio'):
                if not p.is_symlink() and re.fullmatch(re.escape(prefix)+r'[a-zA-Z0-9_.-]+\.otio',p.name):
                    try:p.unlink()
                    except OSError:pass
