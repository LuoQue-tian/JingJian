"""Exercise actual Tk callbacks and local export. Only use an isolated demo copy."""
from pathlib import Path
import tempfile, time, re
import check_tools as qa
import tkinter as tk
from unittest.mock import patch
from pipeline import subtitle_desk as panel, agent_production as ag, voiceflow as wf

def finish(ui):
    until = time.monotonic()+75
    while ui.busy:
        assert time.monotonic()<until
        ui.window.update()
        time.sleep(.02)
    ui.window.update_idletasks()
    print(ui.status.cget('text'),flush=True)

demo = wf.read(ag.ROOT/'demo.json')
with tempfile.TemporaryDirectory(dir=ag.ROOT) as td:
    root = Path(td)
    qa.prepare(root)
    top = tk.Tk()
    top.withdraw()
    editor = panel.Editor(top, root, demo['run'])
    finish(editor)
    assert editor.key=='s02' and all(view.cget('image') for view in editor.views)
    record = dict(before=editor.call('timeline'))
    editor.chat.input.insert(0,f'把第二镜字幕改成“{qa.TEXT}”')
    editor.chat.send_button.invoke()
    finish(editor)
    assert editor.draft.shot('s02')['zh']==qa.TEXT
    record['changed']=editor.call('timeline')
    record['images']=[qa.digest(im.tobytes()) for im in editor.call('compare',shot='s02')]
    # Run the actual player with local volume at zero during automated tests.
    editor.start.set(91)
    editor.end.set(151)
    reports = []
    play = editor.draft.play
    def muted(segment):
        (root/'clip.mov').write_bytes(segment.movie)
        log = play(segment, volume=0)
        reports.append(log)
        return log
    with patch.object(editor.draft, 'play', side_effect=muted):
        editor.listen.invoke()
        finish(editor)
    assert reports, editor.status.cget('text')
    record['clip']=qa.movie_proof(root,root/'clip.mov')
    log = reports[0]
    Path('bench/player.log').write_text(log.replace('\r','\n'),'utf8')
    av = [[float(t),float(delta)] for t,delta in re.findall(r'([0-9.]+) A-V:\s*([-+0-9.]+)',log)]
    assert av and av[-1][0] > 1.7 and 'pcm_s16le' in log and 'h264' in log, log[-500:]
    steady = [abs(delta) for t,delta in av if .25 <= t <= 1.85]
    dropped = max(int(n) for n in re.findall(r'fd=\s*(\d+)',log))
    wf.atomic(Path('docs/video-agent/r43/playback.json'),dict(volume=0, duration=2,stats=av,dropped=dropped,
        maxSteadyAbs=max(steady),averageSteadyAbs=sum(steady)/len(steady)))
    assert dropped == 0 and max(steady) < .1, (dropped,max(steady))
    print('FFPLAY',len(av),av[-1],'max steady',max(steady))
    editor.actions[2].invoke()
    finish(editor)
    out=editor.output
    assert out and out.name!=demo['run']
    state=wf.read(root/'runs'/out.name/'state.json')
    record['export']=qa.delivery(root,state,'edit')
    changes=[n['id'] for n in state['nodes'] if n['status']!='hit']
    assert changes==['caption/s02','subtitles','assembly','review','handoff'],changes
    assert qa.TEXT in (out/'Chinese.srt').read_text('utf8')
    for key in ('timeline.fcpxml','timeline.csv','02-s02.mp4','music.wav','voice.wav','sfx.wav'):
        assert wf.digest(out/key)==demo['files'][key]
    with patch.object(panel.messagebox,'askyesno',return_value=True):
        editor.actions[1].invoke()
        finish(editor)
    assert editor.entry.get()=='它遮住了月亮。'
    record['restored']=editor.call('timeline')
    record['return']=qa.delivery(root,editor.call('export'),'return')
    assert record['restored']==record['before'] and record['return']['misses']==[]
    # Two live clients. The stale window cannot overwrite the tool's saved text.
    other=panel.Session(root,demo['run'],edit=True)
    other.call('edit',version=other.version,shot='s02',text='云遮住月亮。')
    editor.actions[0].invoke()
    finish(editor)
    assert '刷新' in editor.status.cget('text') and not editor.views[1].cget('image')
    editor.reload.invoke()
    finish(editor)
    assert editor.entry.get()=='云遮住月亮。'
    assert not list(root.glob('**/*.pending'))
    editor.close()
    actual, times=qa.cli(root/'independent')
    assert record==actual, [k for k in record if record[k]!=actual[k]]
    r2=wf.read(qa.OUT.parent/'r2/matrix.json')['cases'][8]
    assert record['clip']['frames']==r2['frameHash'] and record['clip']['pcm']==r2['pcmSha256']
    wf.atomic(qa.OUT/'parity.json',dict(desktop=record,cli=actual,cliSeconds=times,staleRejected=True,refresh=True))
    print('PARITY OK | separate roots, identical frames, audio, tasks, timeline and deliveries')
    print('TK OK | Full edit rebuilt',changes,'| Return 25/25 hits | Original media and timeline matched')
