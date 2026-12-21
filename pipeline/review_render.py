"""Local rendition of the approved .jjcut. Cache silent chunks, mux original audio once."""
from pathlib import Path
import tempfile
import shutil
from . import cut_media as media, voiceflow as wf, layers
from .desk_core import check
from .native_review import DEFAULT


def camera(review, count, weight=1):
    # Destination corner expansion, quintic ease matching the native review curve.
    motion = review['motion']
    t = f'(in/{max(1,count-1)})'
    if motion == 'pull':
        t = f'(1-{t})'
    ease = '1' if motion == 'focus' else f'({t}^3*(10-15*{t}+6*{t}^2))'
    r = f'({(review["zoom"]-100)*weight/200}*{ease})'
    corners = []
    for i in range(4):
        for axis, unit, mask in [('x','W',1),('y','H',2)]:
            value = f'{unit}*(1+{r})' if i & mask else f'-{unit}*{r}'
            corners.append(f'{axis}{i}={value}')
    return 'perspective=sense=destination:eval=frame:interpolation=cubic:'+':'.join(corners)


def encode(source, clip, output):
    start, count = clip['a'], clip['b']-clip['a']
    review = clip.get('review', DEFAULT)
    moving = review['motion'] != 'still'
    plates = moving and 'layers' in source
    args = []
    paths = [Path(source['path'])]
    if plates:
        paths = [paths[0].parent/name for name in layers.VIDEO]
    for path in paths:
        args.extend(['-threads','2','-t',str((count+3)/30),*media.seek(dict(path=path),start)])
    w,h = media.shape(source)
    common = 'fps=30:start_time=0,setpts=N/(30*TB)'
    if plates:
        # Keep text planes in screen coordinates throughout the move.
        graph = (f'[0:v]{common},format=yuv444p,{camera(review,count,.4)}[bg];'
                 f'[1:v]{common},format=yuva444p,{camera(review,count)}[actor];'
                 '[bg][actor]overlay=format=yuv444:shortest=1[scene];'
                 '[scene][2:v]overlay=format=yuv444:shortest=1,'
                 f'scale={w}:{h}:flags=lanczos:in_color_matrix=bt601:out_color_matrix=bt709[frame];'
                 '[frame][3:v]overlay=shortest=1[sub];[sub][4:v]overlay=shortest=1')
    else:
        graph = f'[0:v]{common},scale={w}:{h}'
        if moving:
            graph += ','+camera(review,count)
    tags = ['-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709'] if 'layers' in source else []
    media.run('ffmpeg','-v','error','-nostdin','-xerror',*args,'-filter_complex_threads','4',
              '-filter_complex',graph+',setsar=1,format=yuv420p[out]','-map','[out]',
              '-frames:v',str(count),'-an','-c:v','libx264','-threads','6','-bf','0','-g','30','-sc_threshold','0',
              '-preset','veryfast','-crf','14',*tags,output)
    check(int(media.probe(output)[0]['nb_frames'])==count,'缓存镜头帧数异常')


def verify(path, frames):
    v,a,_ = media.probe(path)
    check(v['avg_frame_rate']=='30/1' and int(v['nb_frames'])==frames and a and
          int(a['sample_rate'])==48000 and abs(float(a['duration'])-frames/30)<.035,
          '审片音轨或帧数异常')
    media.run('ffmpeg','-v','error','-nostdin','-xerror','-i',path,
              '-map','0:v:0','-map','0:a:0','-f','null','-')
    return media.digest(path)


def render(folder, project, audio, target, progress):
    check(len(project.sources)==1 and not target.exists(),'仅支持单源新版本')
    src = project.sources[0]
    media.verify(src)
    if 'layers' in src:
        layers.load(Path(src['path']).parent,src['layers'])
    cache = folder/'chunks'
    cache.mkdir(exist_ok=True)
    engine = media.digest(Path(__file__))
    # A has closed GOPs starting at least every second. Only copy from an
    # actual sync sample. Non-aligned trims fall back to encoding the split.
    sync = set()
    if audio==folder/'A.mp4':
        packets = media.run('ffprobe','-v','error','-select_streams','v:0',
                            '-show_entries','packet=pts_time,flags','-of','csv=p=0',audio)
        for line in packets.stdout.decode().splitlines():
            stamp,flags = line.split(',')[:2]
            if 'K' in flags:
                sync.add(round(float(stamp)*30))
    chunks = []
    offset = 0
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        for i,c in enumerate(project.rows):
            d = c.get('review',DEFAULT)
            key = wf.key([engine,src['sha'],src.get('layers'),c['a'],c['b'],d['motion'],d['zoom']])
            file = cache/(key+'.mp4')
            receipt = cache/(key+'.json')
            hit = receipt.exists()
            count = c['b']-c['a']
            copy = not hit and d['motion']=='still' and offset in sync
            progress(f'镜头 {i+1} / {len(project.rows)}  ·  '+('复用' if hit or copy else '编码'))
            if not hit:
                part = tmp/'part.mp4'
                if copy:
                    media.run('ffmpeg','-v','error','-nostdin','-ss',f'{offset/30:.9f}','-i',audio,
                              '-map','0:v:0','-frames:v',str(count),'-c:v','copy',part)
                    check(int(media.probe(part)[0]['nb_frames'])==count,'复用片段帧数错误')
                else:
                    encode(src,c,part)
                part.replace(file)
                wf.atomic(receipt,dict(sha=media.digest(file)))
            sha = media.digest(file)
            check(sha==wf.read(receipt)['sha'],'镜头缓存变化，请重建任务')
            chunks.append(dict(key=key,sha=sha,hit=hit,copied=copy))
            offset += count
        listing = cache/(target.stem+'.txt')
        listing.write_text(''.join('file '+r['key']+'.mp4\n' for r in chunks),'ascii')
        movie = tmp/'result.mp4'
        media.run('ffmpeg','-v','error','-nostdin','-f','concat','-safe','1','-i',listing,
                  '-i',audio,'-map','0:v','-map','1:a','-c','copy','-movflags','+faststart',movie)
        progress('核对成片帧数并完整解码')
        sha = verify(movie,project.timeline()[-1]['end'])
        media.verify(src)
        movie.rename(target)
    return dict(sha=sha,chunks=chunks)


def deliver(src, target, sha, frames):
    target = Path(target).resolve()
    check(target.suffix.lower()=='.mp4' and not target.exists() and not str(target).startswith('\\\\'),
          '请使用新的本机 MP4 文件名')
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        copy = Path(tmp)/'export.mp4'
        shutil.copyfile(src,copy)
        check(verify(copy,frames)==sha,'所选版本不符，导出已取消')
        copy.rename(target)
    return target
