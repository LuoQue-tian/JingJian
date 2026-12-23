"""Windows acceptance through real Tk controls. Dialog choices are scripted; media tools are real."""
import time
from unittest.mock import patch
from pipeline import dialogue_app as ui, studio_session as studio, voiceflow as wf


def exercise(app,args):
    from pipeline import idea, montage, deepseek_text as model
    from contextlib import ExitStack
    from pathlib import Path
    archive=studio.ROOT/'test-story-pro.json'
    if not archive.exists() and '--paid-story-script' not in args:
        archive=Path(__file__).resolve().parent/'tests/fixtures/first-draft.json'
    resume=len(args)==2 and args[0]=='--paid-resume-story'
    live=resume or args in (['--paid-story-script'],['--paid-story-review'])
    with ExitStack() as stack:
        if not live:
            # Old acceptance commands may never trigger a billable request.
            stack.enter_context(patch.object(model,'saved_key',return_value=''))
            stack.enter_context(patch.object(model,'request_json',side_effect=AssertionError('offline test')))
            stack.enter_context(patch.object(app,'authorize',return_value=True))
            stack.enter_context(patch.object(montage,'direct',montage.propose))
            original=studio.propose
            stack.enter_context(patch.object(studio,'propose',lambda text,online:original(text,False)))
            plan=studio.Session.plan
            stack.enter_context(patch.object(studio.Session,'plan',lambda self,online:plan(self,False)))
        if args==['--paid-story-script']:
            ui.fill(app.topic,idea.EXAMPLE)
            with patch.object(ui.messagebox,'askokcancel',return_value=True) as confirm:
                app.ask_btn.invoke()
                while app.busy:
                    app.root.update()
                    time.sleep(.02)
                assert confirm.call_count==1
            if getattr(app,'last_error',''):
                raise RuntimeError(app.last_error)
            studio.ROOT.mkdir(parents=True,exist_ok=True)
            wf.atomic(archive,app.idea_draft)
            print('Live script',app.idea_draft['model'],app.idea_draft['title'],app.idea_draft['shots'])
            app.close()
            return
        run(app,['Story'] if live else args,archive,live,args[1] if resume else None)


def run(app,args,archive,live,resume):
    from pipeline import idea
    root = app.root
    def tick():
        root.update()
        time.sleep(.02)
        if getattr(app,'last_error',''):
            raise RuntimeError(app.last_error)

    def wait():
        tick()
        while app.busy:
            tick()

    def press(button):
        button.invoke()
        wait()

    def play():
        tick()
        m = app.monitor
        m.play()
        start = time.monotonic()
        while m.frame.get()<m.start+10:
            tick()
            assert time.monotonic()-start<10,(m.clock['text'],m.start,m.frame.get(),m.epoch)
        assert m.photo and m.audio and m.audio.poll() is None
        m.play()

    root.update()
    if args==['Reopen']:
        def buttons(widget):
            for child in widget.winfo_children():
                if isinstance(child,ui.tk.Button):
                    yield child
                yield from buttons(child)
        def button(prefix):
            b = next(b for b in buttons(app.body) if b['text'].startswith(prefix))
            assert b.winfo_ismapped() and b.winfo_width()>=b.winfo_reqwidth()-2, prefix
            return b
        for prefix in ['Greet ·','光线 ·']:
            press(next(b for label,b in app.recents if label.startswith(prefix)))
            print('Reopen',app.session.folder,flush=True)
            app.monitor.seek(60)
            press(button('看 A'))
            press(button('看 B'))
            assert app.monitor.frame.get()==60
            press(button('原声 6 秒'))
            print('PCM',app.status['text'],flush=True)
            app.home()
            tick()
        app.close()
        return
    for kind in args or ['Greet','Field']:
        print('START',kind,flush=True)
        app.home()
        edit=kind=='StoryEdit'
        if edit:
            kind='Story'
        if resume:
            assert len(resume)==32 and resume.isalnum()
            app.restore(studio.ROOT/resume)
            wait()
            assert [n['text'] for n in app.session.data['notes']]==['固定近景','慢慢推近']
            assert app.session.data['origin']['idea']['topic']==idea.EXAMPLE
        elif kind.startswith('EditMoon=') or kind.startswith('EditStory='):
            kind,folder=kind.split('=',1)
            app.restore(studio.ROOT/folder)
            wait()
            base=app.session.data['A']['sha']
            press(app.edit_film_btn)
            edits=({0:('月食','满月','为什么满月也会缺一角？'),
                    2:('题字','擦肩','月球轨道是斜的，常常错开阴影。'),
                    3:('月食','入影','钻进影子时，才会出现月食。')}
                   if kind=='EditMoon' else
                   {1:('列车','站台','我赶到站台时，她的车已开了。'),
                    2:('题字','那半句','那半句是，我的地址是……'),
                    3:('灯火','这些年','这些年，我一直没搬家。')})
            for j,(scene,tag,line) in edits.items():
                fields=app.film_fields[j]
                fields[0].set(scene)
                ui.fill(fields[1],tag)
                ui.fill(fields[2],line)
            press(app.preview_film_btn)
            assert len(app.preview_window.frames)==4
            app.preview_window.destroy()
            press(app.film_make)
            assert app.session.data['A']['sha']!=base
            assert studio.Session.open(studio.ROOT/folder).data['A']['sha']==base
            print('Reused', [r['reused'] for r in app.session.data['origin']['execution']],flush=True)
        elif kind=='Greet':
            ui.fill(app.topic,'做一条讲 Greet 的向导英语短课')
            press(app.ask_btn)
            ui.fill(app.fields[0][1],'来认识我们的向导。')
            press(app.make_btn)
        elif kind in ('Story','Moon'):
            if kind=='Story':
                app.idea_editor(wf.read(archive))
                tick()
                if live or edit:
                    ui.fill(app.film_title,'一块钱')
                    for row,word,line in zip(app.film_fields,['毕业','约定','红光','十年后'],["毕业那天，我欠她一块钱。","说好去车站送她，顺便还钱。","我跑到桥上，只剩一点红光。","十年后她问我，那一块钱还算数吗？"],strict=True):
                        ui.fill(row[1],word)
                        ui.fill(row[2],line)
            else:
                ui.fill(app.topic,'做一个20秒的竖屏科普，给小学生讲为什么会发生月食')
                # Offline fixture exercises the real search prompt and the tool boundary.
                moon=dict(title='月食',brief='模拟科普稿',shots=[
                    dict(scene=scene,line=line,word=scene) for scene,line in zip(
                        ['月食','月食光路','题字','月食'],
                        ['为什么满月也会缺一角？','地球挡住了阳光。','月球轨道是斜的，常常错开阴影。','钻进影子时，才会出现月食。'])])
                with patch.object(ui.simpledialog,'askstring',return_value='月食') as ask, \
                     patch.object(idea.deepseek_text,'request_json',return_value=moon), \
                     patch.object(idea,'lookup',return_value=[dict(title='测试',url='',excerpt='离线测试')]):
                    press(app.ask_btn)
                    assert ask.call_args.kwargs['initialvalue']=='月食' and app.idea_draft['sources']
            print('APPROVED',app.read_idea()['title'],app.read_idea()['shots'],flush=True)
            assert app.film_make.winfo_ismapped()
            assert app.film_make.winfo_width()>=app.film_make.winfo_reqwidth()-2
            press(app.film_make)
            assert app.session.data['frames']==(540 if kind=='Story' else 600)
        elif kind=='Track':
            ui.fill(app.topic,'做一条关于坚持的人物混剪')
            press(app.ask_btn)
            ui.fill(app.beats[1][0],'先看脚步停下。')
            press(app.trial_btn)
            assert [p['hit'] for p in app.picks]==[750,270,1230,990,30]
            assert app.rewrite_btn.winfo_ismapped()
            app.choose(3)
            play()
            press(app.rewrite_btn)
            assert app.beats[1][0].get()=='先看脚步停下。'
            ui.fill(app.beats[4][1],'明早')
            press(app.retry_btn)
            press(app.rough_btn)
            assert not app.session.data['origin']['missing']
        else:
            assert kind=='Field'
            ui.fill(app.topic,'光线')
            press(app.demo_btn)
            assert [p['hit'] for p in app.picks]==[2100,9300,16500]
            play()
            app.choose(1)
            play()
            press(app.reject_btn)
            app.choose(2)
            ui.fill(app.a,'545')
            press(app.trim_btn)
            press(app.rough_btn)
        session = app.session
        folder = session.folder
        print('A',folder,flush=True)
        play()
        def comment(frame,op,end=None):
            app.monitor.bar.set(frame)
            tick()
            if end:
                press(app.mark_btn)
                app.monitor.bar.set(end-1)
                tick()
            ui.fill(app.note,op)
            press(app.add_btn)
        if not resume:
            comment(60,'固定近景')
        if resume:
            pass
        elif kind=='Greet':
            comment(180,'慢慢推近，字幕保持不动')
        elif kind=='Track':
            action = session.project.timeline()[3]
            assert action['end']-action['start']==204
            comment(action['start']+15,'慢慢推近',action['start']+165)
        elif kind in ('Story','Moon','EditStory','EditMoon'):
            span=session.project.timeline()[2]
            comment(span['start']+6,'慢慢推近',span['end']-8)
        else:
            comment(600,'慢慢推近',840)
        assert len(session.data['notes'])==2
        with patch.object(ui.messagebox,'askokcancel',return_value=True) as dialog:
            press(app.batch_btn)
            assert dialog.call_count==(2 if live else 1)
        assert session.data['selected']=='B'
        print('B',session.data['B']['details'],flush=True)
        app.home()
        app.restore(folder)
        wait()
        assert app.session.data==session.data
        if kind=='Track':
            assert app.script_btn.winfo_ismapped()
            assert app.script_btn.winfo_width()>=app.script_btn.winfo_reqwidth()-2
            press(app.script_btn)
            assert len(app.jump_buttons)==5
            assert [j['frame'] for j in session.data['origin']['joins']]==[84,183,264,468]
            press(app.jump_buttons[3])
            assert app.monitor.start==0 and app.monitor.frame.get()>=234
            app.monitor.stop()
            app.monitor.seek(0)
        play()
        for side in 'AB':
            press(app.show_a if side=='A' else app.show_b)
            dest = folder/(kind+'-'+side+'.mp4')
            with patch.object(ui.fd,'asksaveasfilename',return_value=str(dest)):
                press(app.export_btn)
            assert wf.digest(dest)==session.data[side]['sha']
        if kind in ('Greet','Story','Moon'):
            app.advanced()
            press(app.handoff_btn)
            assert len(list(folder.glob('JJ_*/Review.lua')))==1
        print('PASS',kind,folder,flush=True)
    app.close()
