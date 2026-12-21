"""Conversation pane for the persistent editing session."""
import tkinter as tk
from .production_desk import BG, PANEL, INK, MINT, MUTED, button, label
from . import deepseek_text as cloud
from .dialogue import Dialogue


class Chat:
    def __init__(self, editor, body, timeline):
        self.editor = editor
        self.dialogue = Dialogue(editor.tools)
        self.timeline = timeline
        self.secret = ''
        self.proposal = None
        card = tk.Frame(body, bg=PANEL, width=356, height=642)
        card.pack(side='left', fill='y', padx=(0, 18))
        card.pack_propagate(False)

        def row():
            frame = tk.Frame(card, bg=PANEL)
            frame.pack(fill='x', padx=16, pady=6)
            return frame

        header = row()
        label(header, '镜间    /    试剪', MINT, 15, PANEL).pack(side='left',padx=(0,14))
        self.toggle = button(header, '收起时间线', self.fold)
        settings = row()
        self.config = button(settings,'DeepSeek 设置',self.settings)
        self.mode = label(settings,'本机模式',MUTED,10,PANEL)
        self.mode.pack(side='left')
        self.log = tk.Text(card, bg=PANEL, fg=INK, wrap='char', font=('Microsoft YaHei UI',11),
                           state='disabled', relief='flat', padx=16, pady=8, spacing2=3, spacing3=8,
                           height=7, width=30, cursor='arrow')
        self.log.pack(fill='both',expand=True)
        self.log.tag_configure('speaker',foreground=MINT)
        self.say('镜间','直接说要改哪一句。\n例如「把第二镜字幕改成“月亮被它遮住了。”」\n\n启用 DeepSeek 后，试试「把这句写得更口语一点」。')
        self.where = label(card,'',MUTED,10,PANEL)
        self.where.pack(fill='x',padx=16)
        self.input = tk.Entry(row(),bg=BG,fg=INK,insertbackground=INK,font=('Microsoft YaHei UI',12),
                              relief='flat',exportselection=False)
        self.input.pack(fill='x',ipady=9)
        self.input.bind('<Return>',lambda e:self.send())
        controls = row()
        self.send_button = button(controls,'发送',self.send,True)
        self.accept = button(controls,'采用建议',self.adopt)
        self.back = button(controls,'撤销',lambda:self.send('撤销'))
        self.enabled(True)

    def say(self, speaker, text):
        self.log.config(state='normal')
        self.log.insert('end',speaker+'\n','speaker')
        self.log.insert('end',text+'\n')
        self.log.config(state='disabled')
        self.log.see('end')

    def enabled(self, active):
        state = 'normal' if active else 'disabled'
        for widget in (self.send_button,self.input,self.config):
            widget.config(state=state)
        for widget, item in [(self.accept,self.proposal),(self.back,self.dialogue.undo)]:
            valid = item and item.version==self.editor.tools.version
            widget.config(state=state if valid else 'disabled')
        if active and hasattr(self.editor,'key'):
            self.where.config(text=f'当前镜头  {self.editor.key.upper()}    ·    输入指令后按回车')

    def fold(self):
        if self.timeline.winfo_manager():
            self.timeline.pack_forget()
            self.toggle.config(text='展开时间线')
        else:
            self.timeline.pack(side='left')
            self.toggle.config(text='收起时间线')

    def launch(self, action):
        ed = self.editor
        if ed.pending():
            self.say('镜间','字幕框还有未保存的内容，请先保存或刷新。')
            return
        self.proposal = None
        ed.work(action, '正在处理指令…', chat=True)

    def send(self, command=None):
        if self.editor.busy:
            return
        msg = command or self.input.get().strip()
        if not msg:
            return
        if not command:
            self.input.delete(0,'end')
        try:
            cloud.no_secret(msg)
        except ValueError as exc:
            self.say('镜间',str(exc))
            return
        self.say('你',msg)
        selected = self.editor.key
        self.launch(lambda:self.dialogue.submit(msg,selected,self.secret))

    def adopt(self):
        proposal = self.proposal
        if proposal and not self.editor.busy:
            self.launch(lambda:self.dialogue.apply(proposal))

    def display(self, result):
        ed = self.editor
        if not self.timeline.winfo_manager() and result.kind in ('focus','edited'):
            self.fold()
        self.proposal = result if result.kind=='suggest' else None
        name = {'focus':'已定位','edited':'已保存','suggest':'建议 · 待采用','answer':'提示'}[result.kind]
        self.say(name+'    '+result.shot.upper(), result.text)
        ed.line.current(next(i for i,s in enumerate(ed.shots) if s['id']==result.shot))
        ed.select()

    def settings(self):
        win = tk.Toplevel(self.editor.window)
        win.title('DeepSeek  ·  字幕改写')
        win.configure(bg=BG)
        win.transient(self.editor.window)
        form = tk.Frame(win,bg=BG)
        form.pack(padx=22,pady=20)
        label(form,'DeepSeek Flash',MINT,15).pack(fill='x')
        note = ('对话启用后，自由改写会发送指令、该镜英中台词、字数限制和同镜上一条建议。'
                '编导页须另点云端起稿，只发送主题与受众。两者每次至多请求一次，按 DeepSeek 账户计费。明确替换、定位、撤销在本机完成。')
        desc = label(form,note,MUTED,10)
        desc.config(wraplength=415)
        desc.pack(fill='x',pady=10)
        cached = cloud.saved_key()
        label(form,'API 密钥' + ('    ·    留空使用已有配置' if cached or self.secret else '')).pack(fill='x')
        key = tk.Entry(form,show='*',width=40,bg=PANEL,fg=INK,insertbackground=INK,exportselection=False)
        key.pack(fill='x',ipady=8,pady=6)
        save = tk.BooleanVar(win,False)
        tk.Checkbutton(form,text='记住新密钥到 Windows 凭据管理器',variable=save,bg=BG,fg=INK,
                       activebackground=BG,activeforeground=INK,selectcolor=PANEL).pack(anchor='w')
        status = label(form,'默认只在本窗口使用，点击启用不会发请求。',MUTED,10)
        status.pack(fill='x',pady=8)

        def set_mode(secret):
            self.secret = secret
            self.mode.config(text='已启用 · 按量计费' if secret else '本机模式', fg=MINT if secret else MUTED)
            key.delete(0,'end')
            win.destroy()

        def enable():
            typed = key.get().strip()
            value = typed or self.secret or cached
            if not cloud.valid_key(value):
                status.config(text='请检查密钥格式。')
                return
            if save.get() and typed:
                try:
                    cloud.remember(value)
                except Exception:
                    status.config(text='无法访问系统凭据，请取消勾选后使用会话模式。')
                    return
            set_mode(value)

        def clear():
            try:
                cloud.forget()
            except Exception:
                status.config(text='系统凭据无法删除，请到 Windows 凭据管理器检查。')
                return
            set_mode('')

        actions = tk.Frame(form,bg=BG)
        actions.pack(fill='x')
        button(actions,'启用',enable,True)
        button(actions,'本机模式',lambda:set_mode(''))
        button(actions,'清除已存密钥',clear)
        win.grab_set()
        key.focus_set()
