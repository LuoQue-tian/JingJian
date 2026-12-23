"""Run from repository root with python -B -m scripts.smoke_offline on Windows."""
from pathlib import Path
from tempfile import mkdtemp

from pipeline import cut_media as media, studio_session as studio


def main():
    bench = Path('bench').resolve()
    bench.mkdir(exist_ok=True)
    root = Path(mkdtemp(prefix='offline-', dir=bench))
    source = root / 'input.mp4'
    subtitles = source.with_suffix('.srt')
    media.run('ffmpeg', '-v', 'error', '-nostdin', '-n',
              '-f', 'lavfi', '-i', 'testsrc2=size=512x288:rate=30:duration=6',
              '-f', 'lavfi', '-i', 'sine=frequency=330:sample_rate=48000:duration=6',
              '-vf', 'pad=640:360:64:36:color=gray', '-c:v', 'libx264',
              '-pix_fmt', 'yuv420p', '-g', '30', '-c:a', 'aac', source)
    subtitles.write_text('1\n00:00:02,000 --> 00:00:03,000\n镜间离线验证\n\n', encoding='utf-8')
    project, picks = studio.search(source, subtitles, '镜间')
    picks[0].update(start=30, end=150)
    session = studio.rough(project, picks, '镜间', root=root)
    session.export(root/'A.mp4')
    session.add(0, '慢慢推近', end=60)
    session.add(60, '固定近景', end=120)
    session.plan(online=False)
    session.confirm()
    session.export(root/'B.mp4')
    restored = studio.Session.open(session.folder)
    for side in 'AB':
        info = media.inspect(root/(side+'.mp4'))
        if info['frames'] != 120 or not info['audio'] or info['sha'] != restored.data[side]['sha']:
            raise RuntimeError(f'{side} 导出核验失败')
    if restored.data['A']['sha'] == restored.data['B']['sha']:
        raise RuntimeError('两版文件相同，请检查返工步骤')
    print('PASS · 120 frames, audio, A/B verified')
    print(root)


if __name__ == '__main__':
    main()
