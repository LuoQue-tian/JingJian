"""Persistent workspace shell. All Tk calls stay on the main thread."""
from concurrent.futures import ThreadPoolExecutor
from queue import SimpleQueue
import re
import tkinter as tk
from tkinter import ttk, simpledialog
from .workspace_widgets import (BG, PANEL, LINE, INK, MUTED, MINT, GOLD, FONT, SOFT,
                                row, text, glyph, touch, fill, Surface, ComposerText, entry)
from . import studio_session as studio, idea

SUGGESTIONS=(
    ('情绪短片','末班车上的告别',idea.EXAMPLE,'film','#8350b7','#f1eafa'),
    ('知识短课','用动画讲 Greet','做一条讲 Greet 的向导英语短课','book','#397cca','#e5f2ff'),
    ('人物混剪','再跑最后一圈','做一条关于坚持的人物混剪','bolt','#bf6d21','#fff1df'))


def stages(label):
    if label.startswith('制作 A'):
        if '中文' in label:
            return ['配音与配乐','绘制镜头','合成样片','核对成片']
        return ['生成分镜','制作分轨','合成样片','核对成片']
    if label.startswith(('制作 B','组装')):
        return ['准备时间线','处理镜头','核对成片']
    if label.startswith('调研'):
        return ['查找参考','编写脚本']
    return [label.split('   ')[0]]


def current_stage(steps,message):
    if len(steps)==1:return 0
    if '完整解码' in message:return len(steps)-1
    if ' / ' in message and '镜头' in message:return len(steps)-2
    if 'DeepSeek' in message or '独立背景' in message or re.match(r'第 \d+ 镜',message):return 1
    return 0


class Workspace:
    def __init__(self,root):
        self.root=root
        root.title('镜间  ·  视频创作工作台')
        root.configure(bg=BG)
        root.geometry(f'{min(1370,root.winfo_screenwidth()-30)}x{min(870,root.winfo_screenheight()-80)}')
        root.minsize(1020,640)
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.report_callback_exception=lambda kind,e,tb:self.error(e)
        self.pool=ThreadPoolExecutor(1)
        self.busy=False
        self.session=self.monitor=None
        self.last_error=''
        self.messages=SimpleQueue()
        self.mark_image=glyph('brand',size=34)
        root.iconphoto(True,self.mark_image)
        self.view=''
        self.nav_hidden=False
        self.task_open=False
        self.details=[]
        self.task_label='暂无任务'
        self.task_result=''
        self.drafts=[]
        self.prompt=''
        self.override=None
        self.term=''
        self.sidebar=tk.Frame(root,width=227,bg=PANEL)
        self.sidebar.pack(side='left',fill='y')
        self.sidebar.pack_propagate(False)
        self.main=tk.Frame(root,bg=BG)
        self.main.pack(side='left',fill='both',expand=True)
        self.build_sidebar()
        top=row(self.main,padx=20,pady=12)
        touch(top,'',self.toggle_sidebar,'sidebar',pad=7).pack(side='left')
        self.header=text(top,'新对话',INK,15,side='left',padx=10)
        self.header.configure(font=(FONT,-15,'bold'))
        touch(top,'高级',self.advanced,'gear',fg=MUTED).pack(side='right')
        text(top,'│',LINE,14,side='right',padx=6)
        self.mode=touch(top,'DeepSeek Flash',self.advanced,'bolt',fg=MINT,bg='#f6f5ff',hover=SOFT,size=13)
        self.mode.pack(side='right')
        tk.Frame(self.main,bg=LINE,height=1).pack(fill='x')
        self.bottom=row(self.main,side='bottom',padx=20,pady=5)
        self.task_btn=touch(self.bottom,'制作进度',self.toggle_task,'flow',fg=MINT,size=13)
        self.task_btn.pack(side='right')
        self.pathbar=tk.Frame(self.bottom,bg=BG)
        self.pathbar.pack(side='left',padx=(0,8))
        self.status=text(self.bottom,'',MUTED,13,side='left',fill='x',expand=True)
        self.status.bind('<Configure>',lambda e:self.status.configure(wraplength=max(150,e.width-8)))
        tk.Frame(self.main,bg=LINE,height=1).pack(side='bottom',fill='x')
        self.body=tk.Frame(self.main,bg=BG)
        self.body.pack(fill='both',expand=True)
        self.main.bind('<Configure>',self.geometry_changed)
        root.bind('<Control-n>',lambda _:self.new_chat())
        root.bind('<Control-o>',lambda _:self.open() if not self.busy else None)
        root.bind('<Escape>',lambda _:self.hide_task())
        self.home()

    def build_sidebar(self):
        side=self.sidebar
        tk.Frame(side,bg=LINE,width=1).pack(side='right',fill='y')
        brand=row(side,PANEL,padx=18,pady=(17,22))
        tk.Label(brand,image=self.mark_image,bg=PANEL,bd=0).pack(side='left')
        text(brand,'镜间',INK,21,side='left',padx=10).configure(font=(FONT,-21,'bold'))
        self.new_btn=touch(side,'新建对话',self.new_chat,'plus',bg=MINT,fg=BG,
                           hover='#5546c3',pad=13,height=10,bold=True,span=198)
        self.new_btn.pack(fill='x',padx=14,pady=(0,11))
        for title,icon,action in [('打开项目','file',self.open),('从长片选段','upload',self.import_source),
                                  ('试用字幕选段','film',self.demo)]:
            b=touch(side,title,action,icon,pad=12,height=9)
            b.pack(fill='x',padx=14,pady=1)
            if icon=='film':self.demo_btn=b
        tk.Frame(side,bg=LINE,height=1).pack(fill='x',padx=18,pady=(16,9))
        search=row(side,PANEL,padx=19,pady=(0,6))
        text(search,'最近项目',MUTED,13,side='left')
        touch(search,'',self.toggle_search,'search',fg=MUTED,size=13).pack(side='right')
        self.query=entry(side,width=13)
        self.query.pack_forget()
        self.query.bind('<KeyRelease>',lambda e:self.history())
        self.query.bind('<Escape>',lambda e:self.toggle_search())
        self.library=tk.Frame(side,bg=PANEL)
        touch(side,'设置与工具',self.advanced,'gear',pad=12,height=10).pack(side='bottom',fill='x',padx=14,pady=12)
        tk.Frame(side,bg=LINE,height=1).pack(side='bottom',padx=18,fill='x')
        self.library.pack(fill='both',expand=True)
        self.projects=tk.Canvas(self.library,bg=PANEL,width=1,height=1,highlightthickness=0)
        self.projects.pack(fill='both',expand=True,padx=12)
        self.items=tk.Frame(self.projects,bg=PANEL)
        item=self.projects.create_window(0,0,anchor='nw',window=self.items)
        self.projects.bind('<Configure>',lambda e:self.projects.itemconfigure(item,width=e.width))
        self.items.bind('<Configure>',lambda _:self.projects.configure(scrollregion=self.projects.bbox('all')))
        self.root.bind('<MouseWheel>',self.scroll_sessions,add='+')

    def scroll_sessions(self,e):
        if str(e.widget).startswith(str(self.projects)) and self.items.winfo_height()>self.projects.winfo_height():
            self.projects.yview_scroll(-int(e.delta/120),'units')

    def toggle_search(self):
        if self.query.winfo_manager():
            self.query.pack_forget()
            fill(self.query,'')
            self.history()
        else:
            self.query.pack(before=self.library,fill='x',padx=16,pady=6,ipady=6)
            self.query.focus_set()

    def history(self):
        for item in self.items.winfo_children():item.destroy()
        names=set()
        self.recents=[]
        term=self.query.get().lower()
        for item in self.drafts:
            if term not in item[0].lower():continue
            title=' '.join(item[0].split())[:10]
            touch(self.items,'草稿 · '+title,lambda d=item:self.resume_draft(d),'history',
                  fg=MINT,pad=10,size=13).pack(fill='x',pady=1)
        for path in sorted(studio.ROOT.glob('*/session.json'),key=lambda p:p.stat().st_mtime,reverse=True):
            try:
                if path.stat().st_size>1024*1024:continue
                data=studio.wf.read(path)
                origin=data['origin']
                name=origin['draft']['word'] if 'draft' in origin else origin['theme']
                if not isinstance(name,str) or term not in name.lower():continue
                folder=path.parent
                selected=self.view=='审片' and self.session and self.session.folder==folder
                if name in names and not selected and not term:continue
                names.add(name)
                label=f'{name[:10]} · {data["frames"]/30:g} 秒'
            except (KeyError,ValueError,TypeError,OSError):
                continue
            b=touch(self.items,label,lambda f=folder:self.restore(f),'history',
                    bg=SOFT if selected else PANEL,fg=MINT if selected else '#43485a',pad=11,height=10,size=13)
            b.pack(fill='x',pady=1)
            self.recents.append((label,b))
        if not self.items.winfo_children():
            text(self.items,'没有匹配的项目' if term else '制作后会保存在这里',MUTED,13,padx=10,pady=6)
        self.projects.yview_moveto(0)

    def toggle_sidebar(self):
        self.nav_hidden=self.sidebar.winfo_ismapped()
        self.layout_sidebar(user=True)

    def layout_sidebar(self,user=False):
        narrow=self.root.winfo_width()<1250 and self.view!='新对话'
        if self.nav_hidden or (narrow and not user):
            self.sidebar.pack_forget()
        elif not self.sidebar.winfo_manager():
            self.sidebar.pack(side='left',fill='y',before=self.main)

    def geometry_changed(self,event):
        width=self.root.winfo_width()
        if getattr(self,'window_width',0)!=width:
            self.window_width=width
            self.layout_sidebar()

    def save_prompt(self):
        if self.view=='新对话' and self.topic.winfo_exists():
            draft=(self.topic.get(),self.lookup.get(),self.override)
            if draft[0].strip() and draft not in self.drafts:
                self.drafts.insert(0,draft)

    def resume_draft(self,draft):
        if self.busy:return
        self.save_prompt()
        self.drafts.remove(draft)
        self.home(draft)

    def new_chat(self):
        if self.busy and not self.task_label.startswith('制作 A'):
            self.say('请先等待当前步骤完成。')
            return
        self.save_prompt()
        self.home(('', '', None))

    def clear(self,title='编导方案'):
        if self.view=='新对话' and hasattr(self,'topic') and self.topic.winfo_exists():
            self.prompt=self.topic.get()
            self.term=self.lookup.get()
        for child in self.body.winfo_children():child.destroy()
        self.monitor=None
        self.view=title
        self.header.configure(text=title)
        for child in self.pathbar.winfo_children():child.destroy()
        if title!='新对话':
            touch(self.pathbar,'创作',self.home,'history',fg=MUTED,size=12,pad=4,height=3).pack(side='left')
            text(self.pathbar,' /  '+title+'    │',MUTED,12,side='left')
        self.history()
        self.layout_sidebar()
        self.say('')

    def demo(self):
        if self.busy:return
        theme=self.topic.get().strip() if self.view=='新对话' else ''
        self.find(studio.DEMO,studio.DEMO.with_suffix('.srt'),theme or '光线')

    def home(self,draft=None):
        if self.busy and not self.task_label.startswith('制作 A'):return
        self.session=self.outline=self.material=None
        self.clear('新对话')
        if draft is not None:self.prompt,self.term,self.override=draft
        if not self.busy:self.hide_task()
        elif self.task_open:
            self.hide_task()
            self.root.after(120,lambda:self.toggle_task() if self.busy and not self.task_open else None)
        self.composer=Surface(self.body,edge='#d9dae5',radius=19,pad=20,shadow=True)
        self.composer.pack(side='bottom',fill='x',padx=23,pady=(0,14))
        base=self.composer.inner
        self.hint=text(base,'',GOLD,13,fill='x')
        self.hint.pack_forget()
        self.edit_area=row(base,padx=3,pady=(0,5))
        self.topic=ComposerText(self.edit_area)
        self.scroll=ttk.Scrollbar(self.edit_area,orient='vertical',command=self.topic.yview)
        self.topic.configure(yscrollcommand=self.scroll.set)
        self.topic.pack(side='left',fill='x',expand=True)
        self.placeholder=tk.Label(self.edit_area,text='写下你的灵感、受众和时长，或粘贴完整的创作需求…',
            bg=BG,fg='#9196a6',font=(FONT,-16),cursor='xterm',bd=0)
        self.placeholder.bind('<Button-1>',lambda _:self.topic.focus_set())
        self.topic.bind('<<Modified>>',self.changed)
        self.topic.bind('<Configure>',self.reflow)
        self.topic.bind('<FocusIn>',lambda _:self.border('#aaa1ee'))
        self.topic.bind('<FocusOut>',lambda _:self.border('#d9dae5'))
        self.topic.bind('<Return>',self.send_key)
        self.topic.bind('<Shift-Return>',self.newline)
        self.topic.bind('<Control-Return>',self.send_key)
        self.topic.bind('<KP_Enter>',self.send_key)
        self.tools=row(base,pady=(2,0))
        self.research=row(base,pady=4)
        self.research.pack_forget()
        text(self.research,'维基百科关键词   ',MUTED,13,side='left')
        self.lookup=entry(self.research,width=35,side='left',fill='x',expand=True)
        touch(self.research,'',self.toggle_research,'close',size=13).pack(side='right')
        touch(self.tools,'导入素材',self.import_source,'upload',fg=MUTED,size=13).pack(side='left')
        self.research_btn=touch(self.tools,'公开资料',self.toggle_research,'globe',fg=MUTED,size=13)
        self.research_btn.pack(side='left',padx=6)
        self.time_btn=touch(self.tools,'自动时长',self.duration_menu,'clock',fg=MUTED,size=13)
        self.time_btn.pack(side='left')
        self.ask_btn=touch(self.tools,'发送',self.ask,'send',bg=MINT,fg=BG,hover='#5043be',
                           size=14,pad=13,height=8,bold=True)
        self.ask_btn.pack(side='right')
        self.counter=text(self.tools,'',MUTED,12,side='right',padx=12)
        self.guide=tk.Frame(self.body,bg=BG)
        self.guide.pack(fill='both',expand=True)
        self.welcome=tk.Frame(self.guide,bg=BG)
        self.welcome.place(relx=.5,rely=.48,anchor='center')
        self.big_mark=glyph('brand',size=54)
        tk.Label(self.welcome,image=self.big_mark,bg=BG,bd=0).pack()
        text(self.welcome,'今天，想拍点什么？',INK,27,pady=(16,7)).configure(font=(FONT,-27,'bold'))
        text(self.welcome,'从一句灵感开始，先和我确认脚本，再制作样片。',MUTED,15,pady=(0,25))
        cards=tk.Frame(self.welcome,bg=BG)
        cards.pack()
        self.examples=[]
        for title,subtitle,action,icon,tint,soft in SUGGESTIONS:
            card=Surface(cards,edge='#e3e4ec',radius=12,pad=10)
            card.configure(width=200)
            card.pack(side='left',padx=6)
            face=card.inner
            badge=tk.Label(face,image=None,bg=soft,bd=0,padx=7,pady=7)
            badge.image=glyph(icon,tint,20)
            badge.configure(image=badge.image,width=34,height=34)
            badge.pack(side='left',padx=(3,10),pady=8)
            copy=tk.Frame(face,bg=BG)
            copy.pack(side='left')
            text(copy,title,INK,14).configure(font=(FONT,-14,'bold'))
            text(copy,subtitle,MUTED,12,pady=(3,0))
            def hover(e,c=card):
                c.edge='#aba3f0' if e.type==tk.EventType.Enter else '#e3e4ec'
                c.refresh()
            def install(widget,action):
                widget.configure(cursor='hand2')
                widget.bind('<Button-1>',lambda _:self.prefill(action))
                widget.bind('<Enter>',hover)
                widget.bind('<Leave>',hover)
                for child in widget.winfo_children():install(child,action)
            install(card,action)
            card.configure(takefocus=True)
            card.bind('<Return>',lambda e,s=action:self.prefill(s))
            self.examples.append(card)
        self.guide.bind('<Configure>',self.fit_home)
        self.set_duration(self.override)
        if self.term:
            self.toggle_research()
            fill(self.lookup,self.term)
        fill(self.topic,self.prompt)
        self.topic.edit_reset()
        self.reflow()
        self.topic.focus_set()
        if self.busy:
            self.ask_btn.configure(state='disabled')
            self.locked.append((self.ask_btn,'normal'))
        self.say('Enter 发送     Shift + Enter 换行     ·     动效短片 9–60 秒')

    def fit_home(self,e):
        if e.height<245:self.welcome.place_forget()
        else:self.welcome.place(relx=.5,rely=.48,anchor='center')

    def border(self,color):
        self.composer.edge=color
        self.composer.refresh()

    def toggle_research(self):
        if self.research.winfo_manager():
            self.research.pack_forget()
            fill(self.lookup,'')
            self.topic.focus_set()
        else:
            self.research.pack(before=self.tools,fill='x',pady=4)
            self.lookup.focus_set()

    def duration_menu(self):
        menu=tk.Menu(self.root,tearoff=False,font=(FONT,-14))
        for duration in (None,10,15,18,30,45,60):
            menu.add_command(label=f'{duration} 秒' if duration else '从需求识别',command=lambda d=duration:self.set_duration(d))
        menu.add_command(label='其他时长…',command=self.custom_duration)
        menu.tk_popup(self.time_btn.winfo_rootx(),self.time_btn.winfo_rooty()-230)

    def custom_duration(self):
        duration=simpledialog.askinteger('动效短片','样片时长（9–60 整秒）',parent=self.root,
                                         minvalue=9,maxvalue=60,initialvalue=self.override or 20)
        if duration is not None:self.set_duration(duration)

    def set_duration(self,value):
        self.override=value
        self.time_btn.configure(text='  '+(f'样片 {value} 秒' if value else '自动时长')+'  ▾',
                                fg=MINT if value else MUTED)
        self.reflow()

    def prefill(self,s):
        if self.topic.get().strip():self.topic.edit_separator()
        fill(self.topic,s)
        self.set_duration(None)
        self.topic.focus_set()

    def newline(self,e):
        e.widget.insert('insert','\n')
        e.widget.see('insert')
        return 'break'

    def send_key(self,e):
        self.ask()
        return 'break'

    def changed(self,event):
        if event.widget.edit_modified():
            event.widget.edit_modified(False)
            self.reflow()

    def reflow(self,event=None):
        if not self.topic.winfo_exists():return
        s=self.topic.get()
        if not s:self.placeholder.place(x=4,y=2)
        else:self.placeholder.place_forget()
        # Count wrapped display rows as well as manual line breaks.
        lines=1
        if self.topic.winfo_width()>50:
            count=self.topic.count('1.0','end-1c','displaylines')
            lines=1+(count[0] if count else 0)
        height=max(3,min(10,lines+1))
        if int(self.topic['height'])!=height:
            self.topic.configure(height=height)
            self.topic.see('insert')
        if lines>10 and not self.scroll.winfo_manager():self.scroll.pack(side='right',fill='y')
        if lines<=10:self.scroll.pack_forget()
        self.counter.configure(text=f'{len(s)} / 6000' if s else '',fg=GOLD if len(s)>6000 else MUTED)
        self.hint.pack_forget()
        if s.strip() and '人物混剪' not in s and '角色混剪' not in s:
            try:
                seconds,_=idea.spec(s,self.override)
                if not self.override:self.time_btn.configure(text=f'  自动 · {seconds} 秒  ▾')
            except ValueError as exc:
                self.time_btn.configure(text='  选择时长  ▾')
                self.notice(str(exc))
        elif not self.override:self.time_btn.configure(text='  自动时长  ▾')

    def notice(self,s):
        if self.view=='新对话':
            self.hint.configure(text=s[:200],wraplength=max(360,self.body.winfo_width()-130))
            self.hint.pack(before=self.edit_area,fill='x',pady=(0,9))

    def close(self):
        if self.busy:
            self.say('制作仍在后台运行，可以最小化窗口。完成后再关闭。')
            return
        self.pool.shutdown(wait=False)
        self.root.destroy()

    def error(self,e):
        self.last_error=str(e)
        self.status.configure(text=self.last_error[:168],fg=GOLD)
        self.notice(self.last_error)
        print('界面提示',e,flush=True)

    def say(self,s):
        self.status.configure(text=s,fg=MUTED)

    def hide_task(self):
        if self.task_open:
            self.tray.destroy()
            self.task_open=False

    def toggle_task(self):
        if self.task_open:
            self.hide_task()
            return
        self.tray=Surface(self.main,edge='#e0dfeb',radius=15,pad=21,shadow=True)
        self.task_open=True
        offset=self.composer.winfo_height()+68 if self.view=='新对话' else 49
        self.tray.place(relx=1,rely=1,x=-12,y=-min(offset,self.main.winfo_height()-240),width=318,anchor='se')
        face=self.tray.inner
        head=row(face)
        text(head,'制作进度',INK,15,side='left').configure(font=(FONT,-15,'bold'))
        touch(head,'',self.hide_task,'down',fg=MUTED,size=12,pad=4,height=1).pack(side='right')
        self.step_rows=[]
        for stage in self.steps if self.details else [self.task_label]:
            self.step_rows.append(text(face,stage,MUTED,13,fill='x',pady=4))
        tk.Frame(face,bg=LINE,height=1).pack(fill='x',pady=8)
        self.detail=text(face,'',MUTED,12,fill='x')
        self.detail.configure(wraplength=267)
        self.refresh_task()

    def refresh_task(self):
        if not self.details:
            self.detail.configure(text='发送需求或开始制作后，可在这里查看步骤。')
            return
        self.task_btn.configure(text='  '+(f'{self.steps[self.step]}   {self.step+1}/{len(self.steps)}'
                                         if self.busy else self.task_result or '制作进度'))
        if not self.task_open:return
        for i,label in enumerate(self.step_rows):
            done=i<self.step or self.task_result=='已完成'
            mark='✓' if done else '●' if i==self.step else '○'
            color='#228567' if done else GOLD if self.task_result=='未完成' and i==self.step else MINT if i==self.step else MUTED
            label.configure(text=f'{mark}    {self.steps[i]}',fg=color)
        self.detail.configure(text=self.details[-1][:130])

    def work(self,label,action,done):
        if self.busy:return
        initial=self.view
        self.busy=True
        self.last_error=''
        if self.monitor:self.monitor.stop()
        self.task_label=label
        self.details=[label]
        self.steps=stages(label)
        self.task_result=''
        self.step=0
        self.hide_task()
        self.refresh_task()
        self.say('正在'+label.split('   ')[0])
        self.locked=[]
        def lock(parent):
            for child in parent.winfo_children():
                if isinstance(child,(tk.Button,tk.Entry,tk.Listbox,tk.Scale,tk.Text,ttk.Combobox)):
                    state=str(child['state'])
                    if state!='disabled':
                        self.locked.append((child,state))
                        child.configure(state='disabled')
                else:lock(child)
        lock(self.body)
        if len(self.steps)>1:self.toggle_task()
        job=self.pool.submit(action)

        def poll():
            finished=job.done()
            changed=False
            while not self.messages.empty():
                msg=str(self.messages.get())
                self.details.append(msg)
                self.step=max(self.step,current_stage(self.steps,msg))
                changed=True
            if not finished:
                if changed:self.refresh_task()
                self.root.after(140,poll)
                return
            self.busy=False
            for w,state in self.locked:
                if w.winfo_exists():w.configure(state=state)
            self.locked=[]
            try:
                result=job.result()
            except Exception as exc:
                self.task_result='未完成'
                self.details.append(str(exc))
                self.refresh_task()
                if self.view=='新对话':self.hide_task()
                self.error(exc)
                return
            self.task_result='已完成'
            self.details.append(label.split('   ')[0]+' · 已完成')
            self.refresh_task()
            self.hide_task()
            self.say('')
            if self.view!=initial and label.startswith('制作 A'):
                self.history()
                self.task_btn.configure(text='  样片已完成')
                self.say('制作完成。点击左侧最近项目即可审片，当前输入已保留。')
                return
            done(result)
        poll()
