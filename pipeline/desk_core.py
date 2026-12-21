from dataclasses import dataclass
import subprocess

def check(ok,reason):
    if not ok: raise ValueError(reason)

def authorize(ops,grants,op,args):
    if not isinstance(op, str) or op not in ops:
        raise ValueError('未知操作')
    capability, fields, handler, revision_arg = ops[op]
    if not grants[capability]:
        raise PermissionError('未授予此操作权限')
    if args.keys() != set(fields):
        raise ValueError('参数与操作不匹配')
    return fields, handler, revision_arg

FPS = 30
SAMPLES = 1600
MAX_FRAMES = 6 * FPS
MAX_BYTES = 128 * 1024 * 1024


@dataclass(frozen=True)
class Segment:
    start: int
    end: int
    revision: int
    movie: bytes


def parts(shots, start, end):
    check(type(start) is int and type(end) is int and 0 <= start < end <= shots[-1]['end']
          and end-start <= MAX_FRAMES, '请输入有效帧范围，最长 180 帧，结束帧不包括在内')
    return [(s['clip'], max(start-s['start'], 0), min(end, s['end'])-s['start'])
            for s in shots if s['start'] < end and s['end'] > start]


def play_media(player, segment, volume=45, size=(324,576)):
    check(player.is_file(), '未找到 FFplay，请检查本机 FFmpeg 完整版')
    result = subprocess.run([player, '-hide_banner', '-autoexit', '-sync', 'audio', '-noframedrop', '-stats',
                             '-volume', str(volume), '-window_title', '镜间 · 区间预览 · Esc 关闭',
                             '-x', str(size[0]), '-y', str(size[1]), '-i', 'pipe:0'],
                            input=segment.movie, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    log = result.stderr.decode('utf8', 'replace')
    check(result.returncode == 0 and 'A-V:' in log and 'Failed to open' not in log,
          '播放器未正常启动音画，请检查音频设备或重新播放')
    return log
