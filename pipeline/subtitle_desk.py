"""A single local edit surface shared by the demo and the production desk."""
import os
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import ImageTk
from .production_desk import BG, PANEL, INK, MINT, MUTED, button, label
from .edit_tools import Session, ag, wf
from .chat_panel import Chat
from .dialogue import Reply


class Editor:
    def __init__(self, window, root, run):
        self.window = window
        self.tools = Session(root, run, edit=True, export=True)
        self.shots = self.tools.call('timeline')
        self.output = None
        self.saved = ''
        self.pool = ThreadPoolExecutor(1)
        self.busy = False
        window.title('镜间   /   对话试剪')
        window.configure(bg=BG)
        body = tk.Frame(window,bg=BG)
        body.pack(padx=18,pady=12)
        main = tk.Frame(body, bg=BG)
        self.chat = Chat(self, body, main)
        main.pack(side='left')
        title = tk.Frame(main, bg=BG)
        title.pack(fill='x')
        label(title, self.draft.topic + '   /   中文小字幕', MINT, 16).pack(side='left', padx=(0,22))
        self.reload = button(title, '刷新时间线', self.refresh)
        from .director_desk import show
        button(title,'新题编导',lambda:show(window))
        bar = tk.Frame(main, bg=BG)
        bar.pack(fill='x', pady=10)
        self.line = ttk.Combobox(bar, width=29, state='readonly', values=[
            f"{s['id']}   {s['start']/30:g} – {s['end']/30:g} 秒    {s['en']}" for s in self.shots])
        self.line.pack(side='left', padx=(0, 12))
        self.line.current(1)
        self.ruler = tk.Frame(main,bg=BG)
        self.ruler.pack(fill='x')
        self.cuts = []
        for index, shot in enumerate(self.shots):
            self.ruler.columnconfigure(index,weight=shot['seconds'])
            part = tk.Button(self.ruler,relief='flat',bd=0,font=('Microsoft YaHei UI',10),width=1,
                             text=f"{shot['id'].upper()} · {shot['start']/30:g}s",
                             cursor='hand2',command=lambda i=index:self.seek(i))
            part.grid(row=0,column=index,sticky='ew',padx=1)
            self.cuts.append(part)
        self.line.bind('<<ComboboxSelected>>', self.select)
        self.entry = tk.Entry(bar, bg=PANEL, fg=INK, insertbackground=INK, width=28,
                              font=('Microsoft YaHei UI', 12), relief='flat')
        self.entry.pack(side='left', ipady=5)
        self.entry.bind('<Return>', lambda event: self.save())
        frames = tk.Frame(main, bg=BG)
        frames.pack()
        self.views = []
        for col, title in enumerate(('原版', '当前草稿')):
            label(frames, title, MUTED).grid(row=0, column=col, pady=4)
            view = tk.Label(frames, bg=PANEL, bd=0)
            view.grid(row=1, column=col, padx=6)
            self.views.append(view)
        bar = tk.Frame(main, bg=BG)
        bar.pack(pady=(10, 2))
        last = self.shots[-1]['end']
        self.start, self.end = tk.StringVar(window), tk.StringVar(window)
        self.bounds = []
        for caption, value in [('起始帧', self.start), ('结束帧（不含）', self.end)]:
            label(bar, caption, MUTED, 10).pack(side='left')
            field = ttk.Spinbox(bar, textvariable=value, from_=0, to=last, width=6)
            field.pack(side='left', padx=(5, 14))
            self.bounds.append(field)
        self.listen = button(bar, '播放原声片段', self.play_range, True)
        label(bar, '最多 6 秒', MUTED, 10).pack(side='left')
        bar = tk.Frame(main, bg=BG)
        bar.pack(pady=8)
        self.actions = [button(bar, '保存并预览', self.save, True),
                        button(bar, '还原全部字幕', self.reset),
                        button(bar, '导出完整版本', self.export),
                        button(bar, '打开交接包', self.show)]
        self.status = label(main, '', MINT, 10)
        self.status.config(wraplength=610)
        self.status.pack(anchor='w')
        window.protocol('WM_DELETE_WINDOW', self.close)
        self.select()

    @property
    def draft(self):
        return self.tools.draft

    def call(self, op, **args):
        return self.tools.call(op, version=self.tools.version, **args)

    def refresh(self):
        if self.pending() and not messagebox.askyesno('刷新时间线', '放弃输入框内尚未保存的修改？', parent=self.window):
            return
        try:
            self.shots = self.tools.call('timeline')
            self.select()
        except Exception as exc:
            self.failed(exc)

    def pending(self):
        return self.entry.get().strip() != self.saved

    def seek(self, index):
        if not self.busy:
            self.line.current(index)
            self.select(True)

    def select(self, event=None):
        if event and self.pending():
            self.line.current(next(i for i,s in enumerate(self.shots) if s['id']==self.key))
            self.status.config(text='请先保存当前输入或刷新时间线，再切换镜头。')
            return
        for i,part in enumerate(self.cuts):
            part.config(bg=MINT if i==self.line.current() else PANEL,
                        fg=BG if i==self.line.current() else MUTED)
        self.key = self.shots[self.line.current()]['id']
        try:
            shot = self.call('shot', shot=self.key)
        except Exception as exc:
            self.failed(exc)
            return
        self.saved = shot['zh']
        self.start.set(max(0, shot['start'] - 15))
        self.end.set(min(shot['end'], int(self.start.get()) + 180))
        self.entry.delete(0, 'end')
        self.entry.insert(0, self.saved)
        self.work(lambda: self.call('compare', shot=self.key))

    def save(self):
        if self.busy:
            return
        text = self.entry.get().strip()
        refresh = not self.views[0].cget('image')
        def apply():
            self.call('edit', shot=self.key, text=text)
            self.saved = text
            return self.call('compare', shot=self.key) if refresh else (None, self.call('frame', shot=self.key))
        self.work(apply)

    def reset(self):
        if messagebox.askyesno('还原全部字幕', '将本草稿的全部中文修改还原到原版，已导出的文件会保留。', parent=self.window):
            try:
                self.call('rollback')
                self.select()
            except (OSError, ValueError, RuntimeError) as exc:
                self.failed(exc)

    def play_range(self):
        if self.pending():
            self.status.config(text='请先保存修改，再播放。')
            return
        try:
            start, end = int(self.start.get()), int(self.end.get())
        except ValueError:
            self.status.config(text='起止帧应填整数。')
            return
        self.work(lambda: self.draft.play(self.call('preview', start=start, end=end)),
                  '正在核对原声与镜头，播放时按 Esc 可关闭。')

    def export(self):
        if self.pending():
            self.status.config(text='请先保存修改，再导出。')
            return
        self.work(lambda: self.call('export'))

    def show(self):
        if self.output:
            os.startfile(str(self.output))

    def failed(self, exc):
        self.output = None
        self.actions[-1].config(state='disabled')
        self.status.config(text=str(exc)[:95])
        for view in self.views:
            view.config(image='')

    def work(self, action, message='正在处理本机版本…', *, chat=False):
        self.busy = True
        self.chat.enabled(False)
        self.status.config(text=message)
        for widget in [self.line, self.entry, self.listen, self.reload, *self.bounds, *self.actions]:
            widget.config(state='disabled')
        future = self.pool.submit(action)
        def poll():
            if not future.done():
                self.window.after(40, poll)
                return
            self.busy = False
            self.chat.enabled(True)
            self.line.config(state='readonly')
            for widget in [self.entry, self.listen, self.reload, *self.bounds, *self.actions[:-1]]:
                widget.config(state='normal')
            try:
                result = future.result()
                self.call('shot', shot=self.key)
                if isinstance(result, Reply):
                    self.chat.display(result)
                    return
                if isinstance(result, str):
                    self.status.config(text=f'已结束播放   ·   第 {self.start.get()} 到 {int(self.end.get())-1} 帧   ·   未导出')
                    if self.output:
                        self.actions[-1].config(state='normal')
                    return
                self.output = None
                if isinstance(result, dict):
                    self.output = self.draft.root / result['package']
                    self.actions[-1].config(state='normal')
                    self.status.config(text='已生成本机交接包，含 MP4、分轨音频、字幕和 FCPXML。')
                    return
                for img, view in zip(result, self.views):
                    if img:
                        img.thumbnail((234, 416))
                        view.image = ImageTk.PhotoImage(img, master=self.window)
                        view.config(image=view.image)
                rev = self.draft.version['revision']
                self.status.config(text=f'草稿 {rev}   ·   镜头中帧对照   ·   按回车保存预览，导出时完成整片检查。')
            except Exception as exc:
                if chat:
                    self.chat.say('镜间',str(exc)[:120])
                self.failed(exc)
        poll()

    def close(self):
        if not self.busy:
            self.chat.secret = ''
            self.pool.shutdown(wait=False)
            self.window.destroy()


def main():
    root = ag.ROOT
    window = tk.Tk()
    window.withdraw()
    try:
        sample = wf.read(root / 'demo.json')
        editor = Editor(window, root, sample['run'])
        window.deiconify()
        import sys
        if '--settings' in sys.argv:
            window.after_idle(editor.chat.settings)
        window.mainloop()
    except Exception as exc:
        messagebox.showerror('无法打开试剪', str(exc)[:200], parent=window)
        raise


if __name__ == '__main__':
    main()
