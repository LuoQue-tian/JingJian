"""Windows UI smoke test. Live local render with a saved script, no remote tools."""
import ctypes
import time
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from PIL import ImageGrab
from pipeline.dialogue_app import Dialogue,fill,deepseek_text as model,studio
from pipeline import idea

def exercise():
    root=tk.Tk()
    app=Dialogue(root)
    root.geometry('1360x830+45+35')
    output=Path('bench/workspace')
    output.mkdir(parents=True,exist_ok=True)

    def tick(delay=.1):
        until=time.monotonic()+delay
        while time.monotonic()<until:
            root.update()
            time.sleep(.01)
        if app.last_error:
            raise AssertionError(app.last_error)

    def snap(name):
        tick(.15)
        hwnd=ctypes.windll.user32.GetParent(root.winfo_id())
        ImageGrab.grab(window=hwnd).save(output/(name+'.png'))

    def wait():
        deadline=time.monotonic()+360
        while app.busy:
            tick()
            assert time.monotonic()<deadline
        tick(.4)

    tick(.5)
    snap('home')
    assert 'Flash' in app.mode['text'] and '09' not in root.title()
    field=app.topic
    field.focus_force()
    text='做一条120秒短片，最后2秒留白。\n'+('站台的长椅上，光线慢慢暗下来。\n'*32)
    fill(field,text)
    tick()
    assert app.hint.winfo_ismapped() and app.scroll.winfo_ismapped()
    assert field.winfo_rooty()>root.winfo_rooty()+root.winfo_height()*.43
    field.mark_set('insert','2.7')
    field.event_generate('<Left>')
    tick()
    assert field.index('insert')=='2.6',field.index('insert')
    field.event_generate('<Right>')
    tick()
    assert field.index('insert')=='2.7'
    field.event_generate('<Shift-Return>')
    tick()
    assert field.get().count('\n')==text.count('\n')+1
    field.event_generate('<Control-z>')
    tick()
    assert field.get()==text
    field.event_generate('<Control-a>')
    tick()
    assert field.tag_ranges('sel')
    field.tag_remove('sel','1.0','end')
    field.mark_set('insert','1.0')
    field.see('insert')
    snap('duration')
    app.set_duration(18)
    tick()
    assert field.get()==text and not app.hint.winfo_ismapped()
    with patch('tkinter.messagebox.askokcancel',return_value=False) as confirm:
        field.event_generate('<Return>')
        tick()
        assert confirm.call_count==1 and 'Flash' in confirm.call_args.args[0]
        assert field.get()==text
    app.new_btn.invoke()
    tick()
    assert not app.topic.get() and app.drafts
    app.resume_draft(app.drafts[0])
    tick()
    assert app.topic.get()==text and app.override==18
    app.toggle_sidebar()
    tick()
    assert not app.sidebar.winfo_ismapped()
    app.toggle_sidebar()
    root.geometry('1030x650+50+40')
    tick(.3)
    assert app.ask_btn.winfo_ismapped()
    app.new_btn.invoke()
    tick()
    draft=studio.wf.read(Path(__file__).resolve().parent/'tests/fixtures/first-draft.json')
    app.idea_editor(draft)
    tick()
    assert app.film_make.winfo_ismapped() and app.film_fields[-1][-1].winfo_ismapped()
    root.geometry('1360x830+45+35')
    tick()
    print('PASS Flash confirmation cancelled, multiline caret, undo, selection, draft and resizing',flush=True)
    app.film_make.invoke()
    tick(.6)
    assert app.busy and app.task_open and root.grab_current() is None
    assert app.film_make.winfo_ismapped()
    snap('progress')
    app.task_btn.invoke()
    assert not app.task_open
    app.task_btn.invoke()
    assert app.task_open
    app.new_btn.invoke()
    tick()
    fill(app.topic,'下一条想拍海边的清晨。')
    assert app.busy
    wait()
    assert app.topic.get()=='下一条想拍海边的清晨。'
    assert app.task_result=='已完成'
    print('PASS background',app.details,flush=True)
    folder=max(studio.ROOT.glob('*/session.json'),key=lambda p:p.stat().st_mtime).parent
    assert studio.wf.read(folder/'approved.json')['title']==draft['title']
    print('A',folder,flush=True)
    app.restore(studio.ROOT/'dc918d1fabc941358f8a36ba1e8148e6')
    wait()
    monitor=app.monitor
    monitor.seek(60)
    tick(.5)
    for side in ('A','B'):
        app.switch(side)
        tick(.6)
        assert app.monitor is monitor and monitor.frame.get()==60 and monitor.photo
    snap('review')
    app.close()
    print('PASS same monitor, A/B matched frame 60',flush=True)

if __name__=='__main__':
    with patch.object(model,'request_json',side_effect=AssertionError('paid API disabled')), \
         patch.object(idea,'lookup',side_effect=AssertionError('public research disabled')):
        exercise()
