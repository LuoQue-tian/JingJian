"""Frame-addressed, lossless 30 fps local preview. No render jobs or delivery writes."""
from dataclasses import dataclass
import json
import subprocess
from . import agent_production as ag
from .executor import check

from .desk_core import FPS, SAMPLES, MAX_FRAMES, MAX_BYTES, Segment, parts, play_media

def encode(folder, package, spans, start, end):
    inputs, cuts = [], []
    for i, (clip, a, b) in enumerate(spans):
        inputs.extend(['-i', package/clip])
        cuts.append(f'[{i}:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[c{i}]')
    count = len(cuts)
    joined = ''.join(f'[c{i}]' for i in range(count)) + f'concat=n={count}:v=1:a=0'
    # Evaluate subtitle fades on the global clock. Only the output starts at zero.
    video = f'{joined},settb=1/{FPS},setpts=N+{start},{ag.FILTER},setpts=N[v]'
    audio = f'[{count}:a]atrim=start_sample={start*SAMPLES}:end_sample={end*SAMPLES},asetpts=PTS-STARTPTS[a]'
    graph = ';'.join([*cuts, video, audio])
    movie = folder/'preview.mov'
    ag.pic.command(folder, *inputs, '-i', package/'mix.wav', '-filter_complex', graph,
                   '-map', '[v]', '-map', '[a]', '-fps_mode', 'passthrough',
                   '-c:v', 'libx264', '-qp', '0', '-preset', 'ultrafast', '-threads', '6',
                   '-pix_fmt', 'yuv420p', '-c:a', 'pcm_s16le', '-movflags', '+faststart', movie)
    check(0 < movie.stat().st_size <= MAX_BYTES, '预览超过 128 MiB，请缩短区间')
    streams = json.loads(subprocess.check_output(
        [ag.pic.PROBE, '-v', 'error', '-show_streams', '-of', 'json', movie]))['streams']
    v, a = streams
    check(v['width']==1080 and v['height']==1920 and v['avg_frame_rate']=='30/1'
          and all(v[k]=='bt709' for k in ('color_space','color_transfer','color_primaries'))
          and int(v['nb_frames'])==end-start and v['pix_fmt']=='yuv420p'
          and a['codec_name']=='pcm_s16le' and a['channels']==2 and a['sample_rate']=='48000'
          and a['time_base']=='1/48000' and a['duration_ts']==(end-start)*SAMPLES
          and a['start_pts']==v['start_pts']==0, '预览帧数或声音时码异常')
    return movie.read_bytes()


def play(segment, volume=45):
    return play_media(ag.pic.FF.with_name('ffplay.exe'), segment, volume)
