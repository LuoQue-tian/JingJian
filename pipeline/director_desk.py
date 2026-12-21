"""Storyboard desk. Worker threads receive data, never Tk objects."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from queue import SimpleQueue
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import messagebox, ttk
from PIL import ImageTk
from . import storyboard as sb, flight, continuity
from .production_desk import BG, PANEL, INK, MINT, MUTED, button, label, LABELS

CAPTIONS = ('英文旁白', '中文小字幕', '画面短语', '依据或例句', '镜头意图', '缺少素材')


class Director:
    def __init__(self, window, root=sb.ag.ROOT):
        self.window, self.root = window, root
        self.pool = ThreadPoolExecutor(1)
        self.events = SimpleQueue()
        self.busy = self.loading = False
        self.draft = self.state = self.signatures = None
        self.approved = {}
        self.index = 0
        self.dirty = False
        self.controls = []
        window.title('镜间    /    编导工作台')
        window.configure(bg=BG)
        window.protocol('WM_DELETE_WINDOW', self.close)
        main = tk.Frame(window,bg=BG)
        main.pack(fill='both',expand=True,padx=20,pady=10)

        def row():
            f = tk.Frame(main,bg=BG)
            f.pack(fill='x',pady=4)
            return f

        def combo(frame, values, width):
            c = ttk.Combobox(frame,values=values,width=width,state='readonly')
            c.pack(side='left',padx=(0,10))
            if values:
                c.current(0)
            self.controls.append(c)
            return c

        top = row()
        label(top,'镜间    /    编导',MINT,16).pack(side='left',padx=(0,30))
        self.history = combo(top,[],31)
        self.history_button = button(top,'恢复版本',self.restore)
        self.controls.append(self.history_button)
        self.save = button(top,'核对并保存',self.save_version)
        self.controls.append(self.save)
        bar = row()
        self.theme = tk.StringVar(window,'用动画讲讲 Greet')
        self.entry = tk.Entry(bar,textvariable=self.theme,bg=PANEL,fg=INK,insertbackground=INK,
                              relief='flat',font=('Microsoft YaHei UI',11),width=30)
        self.entry.pack(side='left',fill='x',expand=True,ipady=7,padx=(0,12))
        self.audience = combo(bar,sb.AUDIENCES,11)
        self.local = button(bar,'本机起稿',self.generate,True)
        self.cloud = button(bar,'云端起稿…',lambda:self.generate(True))
        self.controls += [self.local,self.cloud,self.entry]
        label(main,'本机按词卡起稿，可选 '+' / '.join(sb.WORDS)+'。自由描述可选 DeepSeek，按量计费。',MUTED,10).pack(fill='x')
        self.theme.trace_add('write', self.changed)
        self.audience.bind('<<ComboboxSelected>>', self.changed)
        self.summary = label(main,'01    先输入一个英文单词，再选择受众。',MINT,12)
        self.summary.pack(fill='x',pady=(10,4))

        detail = row()
        self.preview = tk.Label(detail,bg=PANEL,fg=MUTED,text='构图预览',bd=0)
        self.preview.pack(side='left',padx=(0,8))
        self.listing = tk.Listbox(detail,width=25,height=8,bg=PANEL,fg=INK,relief='flat',
                font=('Microsoft YaHei UI',11),selectbackground=MINT,selectforeground=BG,
                highlightthickness=0,exportselection=False,activestyle='none')
        self.listing.pack(side='left',fill='y',padx=(0,16))
        self.listing.bind('<<ListboxSelect>>',self.select)
        right = tk.Frame(detail,bg=BG)
        right.pack(side='left',fill='both',expand=True)
        right.columnconfigure(1,weight=1)
        self.values = {}
        for i,(name,caption) in enumerate(zip(sb.FIELDS,CAPTIONS)):
            label(right,caption,MUTED,10).grid(row=i,column=0,sticky='w',padx=(0,10))
            var = self.values[name] = tk.StringVar(window)
            var.trace_add('write',self.changed)
            item = tk.Entry(right,textvariable=var,bg=PANEL,fg=INK,insertbackground=INK,relief='flat',
                            width=45,font=('Microsoft YaHei UI',11))
            item.grid(row=i,column=1,sticky='ew',ipady=3,pady=2)
            self.controls.append(item)
        self.castbar = row()
        self.who = label(self.castbar,'本镜角色  ',MINT,10)
        self.who.pack(side='left')
        self.pose = combo(self.castbar,list(flight.POSES.values()),10)
        self.look = combo(self.castbar,list(flight.LOOKS.values()),7)
        label(self.castbar,'遮挡、离场或换色原因  ',MUTED,10).pack(side='left')
        self.note = tk.StringVar(window)
        note = tk.Entry(self.castbar,textvariable=self.note,relief='flat',bg=PANEL,fg=INK,
                        insertbackground=INK,font=('Microsoft YaHei UI',10))
        note.pack(side='left',ipady=4,fill='x',expand=True)
        self.controls.append(note)
        self.note.trace_add('write',self.changed)
        self.castbar.pack_forget()
        self.options = options = row()
        label(options,'配乐  ').pack(side='left')
        self.music = combo(options,list(sb.ag.SCORES),13)
        self.listen = button(options,'试听 5 秒',self.audition)
        self.controls.append(self.listen)
        label(options,'风格  ').pack(side='left')
        self.style = combo(options,list(sb.STYLES.values()),13)
        for c in (self.music,self.style,self.pose,self.look):
            c.bind('<<ComboboxSelected>>',self.changed)
        self.assets = label(options,'',MUTED,10)
        self.assets.pack(side='left')
        label(main,'依据和译文须自行核对。仅按所选图解制作，意图为备注，缺少的素材不会自动补画。',MUTED,10).pack(fill='x')
        flags = row()
        self.flags = {}
        for name in sb.CHOICES:
            value = tk.BooleanVar(window)
            toggle = tk.Checkbutton(flags,text=name+'确认',variable=value,command=self.confirm,
                       font=('Microsoft YaHei UI',11),bg=BG,fg=INK,activebackground=BG,
                       activeforeground=MINT,selectcolor=PANEL)
            toggle.pack(side='left',padx=(0,10))
            self.flags[name] = (value,toggle)
        self.make = button(flags,'本机制作',self.render,True)
        self.edit = button(flags,'试剪',self.open_editor)
        self.folder = button(flags,'交接包',lambda:os.startfile(self.root/self.state['package']))
        self.layer_button = button(self.castbar,'分层审片',self.layer_review)
        self.proof = button(self.castbar,'镜头对照',lambda:os.startfile(self.root/self.state['package']/'continuity.jpg'))
        self.status = label(main,'可保存多个版本，恢复后需重新确认。不会自动发布。',MINT,10)
        self.status.config(wraplength=790)
        self.status.pack(fill='x')
        self.versions()
        self.sync()

    def versions(self):
        self.paths = sorted((self.root/'storyboards').glob('?'*64+'.json'),
                            key=lambda p:p.stat().st_mtime,reverse=True)
        names = []
        for p in self.paths:
            try:
                word = sb.wf.read(p)['word']
                if not isinstance(word,str) or not word.isascii() or not word.isalpha():
                    word = '?'
            except (OSError,ValueError,TypeError,KeyError):
                word = '?'
            names.append(datetime.fromtimestamp(p.stat().st_mtime).strftime('%m/%d %H:%M')+'   '+word+'   '+p.stem[:6])
        self.history.config(values=names)
        if names:
            self.history.current(0)

    def sync(self):
        for widget in self.controls:
            enabled = 'readonly' if isinstance(widget,ttk.Combobox) else 'normal'
            widget.config(state='disabled' if self.busy else enabled)
        ready = self.signatures and not self.busy
        for name,(value,toggle) in self.flags.items():
            value.set(name in self.approved)
            toggle.config(state='normal' if ready else 'disabled')
        self.make.config(state='normal' if ready and self.approved==self.signatures else 'disabled')
        can_layer=self.state and not self.busy and self.draft and self.draft.get('cast') and all(
            s.get('actor')=='character.guide@1' and s.get('pose')!='cover' for s in self.draft['cast'])
        self.layer_button.config(state='normal' if can_layer else 'disabled')
        self.proof.config(state='normal' if self.state and not self.busy and 'cast' in self.draft else 'disabled')
        for widget in (self.edit,self.folder):
            widget.config(state='normal' if self.state and not self.busy else 'disabled')

    def cast_controls(self):
        mode = list(sb.STYLES)[self.style.current()]
        if mode in continuity.CAST:
            self.actor = continuity.CAST[mode]
            self.who.config(text=sb.STYLES[mode]+'  ')
            if self.cast[0]['actor']!=self.actor.ACTOR:
                self.cast = self.casts.setdefault(mode,continuity.defaults(len(self.cast),mode))
                self.loading = True
                self.set_ref()
                self.loading = False
            if not self.castbar.winfo_manager():
                self.castbar.pack(fill='x',pady=4,before=self.options)
        else:
            self.castbar.pack_forget()

    def changed(self,*_):
        if self.loading or not self.draft:
            return
        row = {k:v.get() for k,v in self.values.items()}
        self.dirty |= (row != self.draft['shots'][self.index] or self.music.get()!=self.draft['music']
                       or self.style.get()!=sb.STYLES[self.draft['style']])
        self.cast_controls()
        ref = self.cast[self.index]
        current = dict(ref,pose=list(self.actor.POSES)[self.pose.current()],
                       look=list(self.actor.LOOKS)[self.look.current()],note=self.note.get())
        self.dirty |= current!=ref
        self.cast[self.index] = current
        self.draft['shots'][self.index] = row
        self.signatures = self.state = None
        self.summary.config(text='内容有修改    /    核对并保存后更新镜长、素材与确认项')
        self.assets.config(text='')
        self.preview.config(image='',text='待核对')
        self.status.config(text='稿件、选曲或风格改动后点「核对并保存」。若改了主题或受众，请重新起稿。')
        self.sync()

    def select(self,event=None):
        if self.draft and self.listing.curselection():
            self.index = self.listing.curselection()[0]
            self.loading = True
            self.set_ref()
            for k,v in self.values.items():
                v.set(self.draft['shots'][self.index][k])
            self.loading = False
            if self.signatures:
                self.preview.config(image=self.frames[self.index],text='')

    def set_ref(self):
        ref = self.cast[self.index]
        self.pose.config(values=list(self.actor.POSES.values()))
        self.look.config(values=list(self.actor.LOOKS.values()))
        self.pose.set(self.actor.POSES[ref['pose']])
        self.look.set(self.actor.LOOKS[ref['look']])
        self.note.set(ref['note'])

    def load(self,draft):
        self.draft = draft
        mode = draft['style'] if 'cast' in draft else 'flight'
        self.actor = continuity.CAST[mode]
        self.cast = list(draft['cast']) if 'cast' in draft else continuity.defaults(len(draft['shots']))
        self.casts = {mode:self.cast}
        self.dirty = False
        self.approved.clear()
        self.state = None
        self.index = 0
        self.loading = True
        self.theme.set(draft['theme'])
        self.audience.set(draft['audience'])
        self.music.set(draft['music'])
        self.style.set(sb.STYLES[draft['style']])
        self.cast_controls()
        self.loading = False
        self.save_version()

    def save_version(self):
        try:
            if not self.draft or (self.theme.get().strip(),self.audience.get()) != (self.draft['theme'],self.draft['audience']):
                raise ValueError('请先按当前主题和受众起稿。')
            d = dict(self.draft,music=self.music.get(),style=list(sb.STYLES)[self.style.current()])
            if d['style'] in continuity.CAST:
                d['cast'] = list(self.cast)
            else:
                d.pop('cast',None)
            _,_,plan,sig = sb.review(d)
            b = plan['brief']
            materials = sb.ag.ex.shelf.resolve(plan['lock'])
            self.frames = []
            for shot in b['shots']:
                scene = sb.ag.art.create(d['word'],shot,materials[shot['asset']],len(b['shots']))
                frame = scene.frame(scene.n//2).resize((99,176))
                self.frames.append(ImageTk.PhotoImage(frame,master=self.window))
            sb.archive(self.root,d)
            self.draft = d
            self.signatures = sig
            self.dirty = False
            self.approved = {k:v for k,v in self.approved.items() if sig[k]==v}
            missing = [str(i) for i,r in enumerate(d['shots'],1) if r['need']!='无']
            warning = '    缺素材，按图解替代  '+', '.join(missing) if missing else ''
            self.summary.config(text=f"{d['word']}    /    {len(b['shots'])} 镜    ·    {b['duration']} 秒    ·    点左侧逐镜修改"+warning)
            self.assets.config(text='  +  '.join(sb.ag.art.LAYOUTS[d['style']]))
            self.listing.delete(0,'end')
            for i,s in enumerate(b['shots'],1):
                cue = self.actor.POSES[s['cast']['pose']]+' · '+self.actor.LOOKS[s['cast']['look']] if 'cast' in s else s['direction'].split('|')[1]
                self.listing.insert('end',f" {i:02}   {s['seconds']}s   {cue}")
            self.listing.select_set(self.index)
            self.select()
            self.versions()
            match = sb.WORDS.get(d['word'].lower())
            note = '所选风格与词卡不同，请核对画面与旁白。' if match and match[0]!=d['style'] else '左侧为镜头中帧，不含字幕。'
            self.status.config(text='已保存。'+note+'核对稿件、图解与配乐后勾选四项即可试制。')
        except (OSError,ValueError) as exc:
            self.signatures = None
            self.status.config(text=str(exc)[:130])
        self.sync()

    def can_replace(self):
        return not self.dirty or messagebox.askokcancel('尚未保存',
                    '要放弃未保存的修改吗？取消后可先点「核对并保存」。',parent=self.window)

    def restore(self):
        if self.history.current() < 0 or not self.can_replace():
            return
        path = self.paths[self.history.current()]
        def read():
            draft = sb.restore(path)
            try:
                return draft, sb.delivery(self.root,draft)
            except (ValueError,OSError,KeyError,TypeError):
                return draft, False
        def accept(result):
            draft,state = result
            self.load(draft)
            if state:
                self.done(state)
            elif state is False:
                self.status.config(text='分镜已恢复。旧交付未通过校验，暂不开放试剪。')
        self.start(read,accept)

    def audition(self):
        if not self.draft or not self.signatures:
            self.status.config(text='先核对并保存，试听将按实际镜长安排节拍。')
            return
        music = self.draft['music']
        seconds = sum(sb.ag.duration(row['en'].strip(),row['zh'].strip()) for row in self.draft['shots'])
        def play():
            with TemporaryDirectory() as folder:
                sb.ag.sound.score(Path(folder),sb.ag.SCORES[music],seconds)
                player = sb.ag.pic.FF.with_name('ffplay.exe')
                subprocess.run([player,'-nodisp','-autoexit','-loglevel','error','-volume','35',
                                '-t','5','-af','afade=t=out:st=4.5:d=0.5',Path(folder)/'score.wav'],
                               timeout=10,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        self.start(play,lambda _:self.status.config(text=music+'    /    试听结束，成片将自动为配音降低音量。'))

    def generate(self,online=False):
        if not self.can_replace():
            return
        if online and not messagebox.askokcancel('DeepSeek 起稿',
                '本次仅发送主题和受众，最多请求一次，输出上限 1200 tokens，按账户实际用量计费。'
                '不发送素材和旧稿。请先在「设置 DeepSeek」中保存密钥。',parent=self.window):
            return
        args = self.theme.get(),self.audience.get()
        self.start(lambda:sb.propose(*args,online=online),self.load)

    def confirm(self):
        self.approved = {k:self.signatures[k] for k,(v,_) in self.flags.items() if v.get()}
        self.sync()

    def render(self):
        draft, approvals = self.draft, self.approved.copy()
        def progress(state,n,total,task):
            self.events.put(f"{n} / {total}    {LABELS.get(task.split('/')[0],task)}")
        self.start(lambda:sb.produce(self.root,draft,approvals,progress),self.done)

    def done(self,state):
        self.state = state
        self.status.config(text='本机制作完成    ·    可进入试剪或打开交接包。画面、配音与使用权仍待人工核对。')

    def start(self,action,accept):
        self.busy = True
        self.sync()
        self.status.config(text='处理中…')
        job = self.pool.submit(action)
        def poll():
            while not self.events.empty():
                self.status.config(text=self.events.get())
            if not job.done():
                self.window.after(80,poll)
                return
            self.busy = False
            try:
                accept(job.result())
            except Exception as error:
                self.status.config(text=str(error)[:130] if isinstance(error,ValueError) else '未完成，请检查本机环境与文件。')
            self.sync()
        poll()

    def layer_review(self):
        from . import layers, layer_builder
        from .cut_desk import Desk
        from uuid import uuid4
        draft=self.draft
        def prepare():
            state=sb.delivery(self.root,draft)
            if not state:raise ValueError('先完成编导交付')
            folder=self.root/'layers'/(state['run'][:12]+'-'+uuid4().hex[:8])
            layer_builder.export(self.root/state['package'],folder)
            return folder,layers.open_project(folder)
        def accept(pair):
            folder,project=pair
            child=tk.Toplevel(self.window)
            desk=Desk(child)
            desk.project=project
            desk.refresh('分层就绪，保存草稿可保留素材引用。',1)
            self.status.config(text='已生成独立分层素材  '+str(folder))
        self.start(prepare,accept)

    def open_editor(self):
        from .subtitle_desk import Editor
        child = tk.Toplevel(self.window)
        try:
            Editor(child,self.root,self.state['run'])
        except (ValueError,OSError,KeyError,TypeError):
            child.destroy()
            self.status.config(text='无法校验交付，请检查版本与文件。')

    def close(self):
        if not self.busy and self.can_replace():
            self.pool.shutdown(wait=False)
            self.window.destroy()


def show(parent):
    Director(tk.Toplevel(parent))


if __name__ == '__main__':
    app = tk.Tk()
    Director(app)
    app.mainloop()
