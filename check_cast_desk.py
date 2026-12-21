"""Hidden, local-only UI acceptance including reference drift and restoring a prior cut."""
from pathlib import Path
import tkinter as tk
from time import monotonic,sleep
from unittest.mock import patch
from pipeline.director_desk import Director, sb
from pipeline.quick_edit import Draft
from check_flight import ROOT, OUT, fixture


def click(btn):
    btn.invoke()
    deadline = monotonic()+240
    while desk.busy:
        top.update()
        sleep(.03)
        assert monotonic()<deadline
    top.update_idletasks()
    assert not errors, errors
    print(desk.status.cget('text'),flush=True)


def select(index):
    desk.listing.selection_clear(0,'end')
    desk.listing.selection_set(index)
    desk.select()


if __name__=='__main__':
    errors = []
    top = tk.Tk()
    top.withdraw()
    top.report_callback_exception = lambda kind,value,tb:errors.append(value)
    desk = Director(top, ROOT)
    with patch.object(sb.cloud,'request_json',side_effect=AssertionError):
        click(desk.local)
        assert desk.draft['word']=='Greet' and desk.castbar.winfo_manager()
        assert len(desk.frames)==3 and not desk.approved
        select(2)
        assert desk.pose.get()=='挥手' and desk.look.get()=='黄外套'
        for style,expected in [('flight','上升'),('guide','挥手')]:
            desk.style.set(sb.STYLES[style])
            desk.changed()
            click(desk.save)
            assert desk.pose.get()==expected and desk.signatures
        desk.theme.set('讲讲 Rhythm')
        click(desk.local)
        assert not desk.castbar.winfo_manager() and 'cast' not in desk.draft
        original = fixture('Return')
        target = sb.archive(ROOT,original)
        desk.versions()
        desk.history.current(desk.paths.index(target))
        click(desk.history_button)
        assert desk.state and desk.proof['state']=='normal' and not desk.approved
        for _,box in desk.flags.values():
            box.invoke()
        select(1)
        desk.look.current(1)
        desk.changed()
        click(desk.save)
        assert not desk.signatures and desk.make['state']=='disabled' and 's02' in desk.status.cget('text')
        desk.note.set('第二镜用青玉色表现想象，下一镜恢复琥珀色')
        click(desk.save)
        assert set(desk.approved)=={'主题','稿件','配乐'} and desk.make['state']=='disabled'
        desk.flags['风格'][1].invoke()
        assert desk.make['state']=='normal'
        click(desk.make)
        assert desk.state and desk.state['run']==sb.wf.read(OUT/'variant.json')['state']['run']
        assert all(n['status']=='hit' for n in desk.state['nodes'])
        select(0)
        assert desk.pose.get()=='离场' and desk.look.get()=='琥珀'
        select(1)
        assert desk.look.get()=='青玉' and desk.note.get()
        base = Draft(ROOT,desk.state['run'])
        initial = base.shot('s02')['zh']
        base.edit('s02','它还会飞回来吗？',base.version['revision'])
        result = base.export(base.version['revision'])
        edited = Draft(ROOT,result['run'])
        assert edited.options==base.options and edited.shot('s02')['zh']=='它还会飞回来吗？'
        assert all(edited.files[k]==base.files[k] for k in
                   ('01-s01.mp4','02-s02.mp4','03-s03.mp4','music.wav','voice.wav','sfx.wav','timeline.fcpxml'))
        base.rollback(base.version['revision'])
        assert base.shot('s02')['zh']==initial
        desk.history.current(desk.paths.index(target))
        click(desk.history_button)
        assert desk.state['run']==sb.wf.read(OUT/'Return.json')['state']['run']
        assert desk.cast==original['cast'] and not desk.approved
        sb.wf.atomic(OUT/'desk.json',dict(legacy=True,blockedMissingNote='s02',reconfirm=['风格'],
                     switchedBack=desk.state['run'],edited=result,subtitleRollback=True,
                     dimensions=[top.winfo_reqwidth(),top.winfo_reqheight()]))
        print('PASS')
    desk.close()
