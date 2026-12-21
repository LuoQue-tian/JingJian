"""Windows offline editing desk. Only the UI can grant a new project editing rights."""
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog as fd, messagebox
from concurrent.futures import ThreadPoolExecutor

from . import cut_media as media
from . import resolve_panel
from .review_ops import LABEL
from .cut_project import Project,seconds,FPS,check
from .desk_widgets import BG,INK,MINT,MUTED,button,label,PANEL

BLACK='#0b1119'
SLATE='#25394b'
GOLD='#f5c885'
FONT='Microsoft YaHei UI'
CLOCK=media.clock


def row(p,color=BG,**pack):
    f=tk.Frame(p,bg=color)
    f.pack(fill='x',**pack)
    return f


def text(p,s='',color=INK,size=14,**pack):
    l=label(p,s,color,-size,p['bg'])
    l.pack(**(pack or {'fill':'x'}))
    return l


def btn(p,s,action,main=False):
    b=button(p,s,action,main)
    b.configure(font=(FONT,-14,'bold' if main else 'normal'),padx=9,pady=3,
                bg=MINT if main else SLATE,takefocus=True)
    b.pack_configure(padx=(0,6))
    return b


def entry(p,value='',width=12,**pack):
    e=tk.Entry(p,relief='flat',font=(FONT,-14),bg=BLACK,fg=INK,insertbackground=MINT,width=width)
    e.insert(0,value)
    e.pack(ipady=6,**pack)
    return e


def fill(e,s):
    e.delete(0,'end')
    e.insert(0,s)


class Desk:
    def __init__(self,root):
        self.root=root
        self.pool=ThreadPoolExecutor(1)
        self.busy=False
        self.project=Project(edit=True,export=True)
        self.i=self.head=0
        self.request=None
        self.volume=45
        self.last_preview=self.output=None
        self.error=''
        root.configure(bg=BG)
        root.geometry(f"{min(1230,root.winfo_screenwidth()-30)}x{min(840,root.winfo_screenheight()-84)}")
        root.minsize(1060,660)
        root.protocol('WM_DELETE_WINDOW',self.close)
        top=row(root,padx=15,pady=(12,8))
        text(top,'镜间',MINT,24,side='left')
        text(top,'   /   审片台   0.4     ',MUTED,14,side='left')
        self.new=btn(top,'新建',self.reset)
        self.open=btn(top,'打开工程',self.load)
        self.save=btn(top,'保存',self.store)
        btn(top,'另存为',lambda:self.store(True))
        btn(top,'达芬奇 MCP',lambda:resolve_panel.show(self))
        self.export=btn(top,'导出原剪',self.deliver,True)
        self.export.pack_configure(side='right')
        self.progress=text(top,'本地优先   ·   可离线使用    ',MUTED,13,side='right')
        self.status=text(root,'',MINT,14,side='bottom',fill='x',padx=17,pady=9)
        tl=row(root,PANEL,side='bottom',padx=14)
        track=row(tl,PANEL,padx=12,pady=(8,5))
        text(track,'时间线   ',INK,16,side='left')
        self.total=text(track,'',MUTED,13,side='left')
        self.back=btn(track,'撤销',lambda:self.change('rollback'))
        self.left=btn(track,'← 前移',lambda:self.adjust('move',self.i-1))
        self.right=btn(track,'后移 →',lambda:self.adjust('move',self.i+1))
        self.split=btn(track,'在此分割',self.split_here)
        self.delete=btn(track,'删除',lambda:self.adjust('delete'))
        self.canvas=tk.Canvas(tl,height=88,bg=BLACK,highlightthickness=0)
        self.canvas.pack(fill='x',padx=12,pady=5)
        self.canvas.bind('<Configure>',self.draw)
        self.canvas.bind('<ButtonRelease-1>',self.scrub)
        tools=row(tl,PANEL,padx=12,pady=(0,10))
        text(tools,'原片入点  ',MUTED,side='left')
        self.from_sec=entry(tools,width=10,side='left')
        text(tools,' 秒     出点  ',MUTED,side='left')
        self.to_sec=entry(tools,width=10,side='left')
        text(tools,' 秒    ',MUTED,side='left')
        self.trim=btn(tools,'应用裁剪',lambda:self.adjust('trim',(seconds(self.from_sec.get()),seconds(self.to_sec.get()))))
        self.source_clock=text(tools,'',MINT,13,side='right')
        frame=tk.Frame(root,bg=BG)
        frame.pack(fill='both',expand=True,padx=14,pady=(0,9))
        left=tk.Frame(frame,width=224,bg=PANEL)
        left.pack(side='left',fill='y')
        left.pack_propagate(False)
        right=tk.Frame(frame,width=348,bg=PANEL)
        right.pack(side='right',fill='y')
        right.pack_propagate(False)
        center=tk.Frame(frame,bg=BLACK)
        center.pack(fill='both',expand=True,padx=9)
        text(left,'素材库',INK,17,fill='x',padx=12,pady=12)
        library=row(left,PANEL,padx=9)
        self.import_btn=btn(library,'＋ 导入 MP4',self.add,True)
        btn(library,'加入',self.append)
        text(left,'首次导入自动加入时间线',MUTED,12,fill='x',padx=11,pady=6)
        self.demo=btn(row(left,PANEL,side='bottom',padx=9,pady=9),'试剪双片示例',lambda:self.example(False))
        self.longdemo=btn(row(left,PANEL,side='bottom',padx=9),'试剪 11 分钟素材',lambda:self.example(True))
        self.bin=tk.Listbox(left,bg=PANEL,fg=INK,selectbackground=SLATE,selectforeground=MINT,
            font=(FONT,-14),bd=0,highlightthickness=0,exportselection=False,activestyle='none')
        self.bin.pack(fill='both',expand=True,padx=10,pady=4)
        self.bin.bind('<Double-Button-1>',lambda e:self.append())
        player=row(center,BLACK,side='bottom',padx=10,pady=9)
        self.preview_btn=btn(player,'▶  本镜',lambda:self.play(True),True)
        btn(player,'跨镜 6 秒',self.play)
        self.prev=btn(player,'−1 帧',lambda:self.seek(self.head-1))
        self.next=btn(player,'+1 帧',lambda:self.seek(self.head+1))
        self.timer=text(player,'',MINT,14,side='right')
        self.info=text(center,'',MUTED,13,fill='x',padx=14,pady=9)
        self.picture=tk.Label(center,bg=BLACK,fg=INK,font=(FONT,-17),text='从左侧「分层示例」开始\n\n或导入自己的 MP4',compound='center')
        self.picture.pack(fill='both',expand=True)
        tabs=row(right,PANEL,padx=10,pady=10)
        from .review_panel import Review
        self.review=Review(self,right)
        self.reviewtab=btn(tabs,'逐镜反馈',lambda:self.tab(None))
        layers_bar=row(left,PANEL,before=self.bin,padx=9,pady=5)
        self.demo_layers=btn(layers_bar,'分层示例',lambda:self.review.layered(True),True)
        self.open_layers=btn(layers_bar,'打开分层',self.review.layered)
        self.demo_review=btn(row(left,PANEL,before=self.bin,padx=9,pady=4),'12 秒审片   A / B',self.review.demo)
        self.cmdtab=btn(tabs,'剪辑指令',lambda:self.tab(False))
        self.htab=btn(tabs,'主题粗剪',lambda:self.tab(True))
        self.command_box=tk.Frame(right,bg=PANEL)
        self.topic_box=tk.Frame(right,bg=PANEL)
        cmd=self.command_box
        text(cmd,'本地规则   /   确认后才更改时间线',MUTED,13)
        self.instruction=entry(cmd,'把第1段开头剪掉2秒',fill='x',pady=8)
        self.suggest_btn=btn(row(cmd,PANEL),'查看修改',self.suggest,True)
        self.apply_btn=btn(self.suggest_btn.master,'确认应用',self.confirm)
        self.proposal=text(cmd,'',GOLD,13,fill='x',pady=8)
        self.proposal.configure(wraplength=294)
        text(cmd,'点击填入示例',MUTED,13)
        for s in ['把第1段开头剪掉2秒','在第1段第3秒分割','把第2段移到第1段','删除第2段']:
            w=text(cmd,'↗   '+s,MINT,14,fill='x',pady=2)
            w.config(cursor='hand2')
            w.bind('<Button-1>',lambda e,value=s:fill(self.instruction,value))
        topic=self.topic_box
        text(topic,'按字幕匹配，可排除词，如 光线 -夜晚',MUTED,13)
        self.keyword=entry(topic,'光线',fill='x',pady=5)
        bar=row(topic,PANEL)
        self.search=btn(bar,'查找片段',self.find,True)
        self.choose_srt=btn(bar,'另选 SRT',lambda:self.find(True))
        self.selection=text(topic,'优先读取同名字幕，可手动改选。',GOLD,13,fill='x',pady=4)
        self.apply_theme=btn(row(topic,PANEL,side='bottom',pady=6),'用勾选片段替换时间线',self.accept_theme)
        self.scroller=tk.Canvas(topic,bg=PANEL,highlightthickness=0)
        scroll=tk.Scrollbar(topic,command=self.scroller.yview)
        scroll.pack(side='right',fill='y')
        self.scroller.config(yscrollcommand=scroll.set)
        self.scroller.pack(fill='both',expand=True)
        self.cards=tk.Frame(self.scroller,bg=PANEL)
        self.scroller.create_window((0,0),window=self.cards,anchor='nw',width=278)
        self.cards.bind('<Configure>',lambda e:self.scroller.configure(scrollregion=self.scroller.bbox('all')))
        self.tab(None)
        self.reset_choices()
        self.refresh()
        root.bind('<Control-s>',lambda e:self.store())
        root.bind('<Control-z>',lambda e:self.change('rollback'))
        root.report_callback_exception=self.exception

    def exception(self,kind,value,tb):
        self.warn(str(value) or '无法执行，请检查素材与输入。')

    def warn(self,msg):
        self.error=msg
        self.status.configure(text=msg.replace('\n',' ')[:95],fg=GOLD)

    def say(self,msg):
        self.error=''
        self.status.configure(text=msg[:100],fg=MINT)

    def tab(self,topic):
        self.review.box.pack_forget()
        self.command_box.pack_forget()
        self.topic_box.pack_forget()
        (self.review.box if topic is None else self.topic_box if topic else self.command_box).pack(fill='both',expand=True,padx=12,pady=(0,6))
        for b,on in ((self.htab,topic is True),(self.cmdtab,topic is False),(self.reviewtab,topic is None)):
            b.config(bg=MINT if on else SLATE,fg=BG if on else INK)

    def task(self,txt,action,done):
        if self.busy:return
        self.busy=True
        self.say(txt+'…')
        self.progress.configure(text=txt+'   ')
        self.root.configure(cursor='wait')
        job=self.pool.submit(action)
        def poll():
            if not job.done():
                self.root.after(65,poll)
                return
            self.root.configure(cursor='')
            self.busy=False
            self.progress.configure(text='本地优先   ·   可离线使用    ')
            try:done(job.result())
            except Exception as exc:self.warn(str(exc))
        poll()

    def can_leave(self):
        return not self.busy and (not self.project.dirty or messagebox.askokcancel(
            '未保存的工程','放弃未保存的修改？取消后可先点保存。',parent=self.root))

    def close(self):
        if self.can_leave():
            self.pool.shutdown(wait=False)
            self.root.destroy()

    def reset(self):
        if self.can_leave():
            self.project=Project(edit=True,export=True)
            self.refresh('已新建空白工程')

    def example(self,long):
        if not self.can_leave():return
        project=Project(edit=True,export=True)
        paths=[media.DEMO/s for s in (['Field.mp4'] if long else ['Dawn.mp4','Dusk.mp4'])]
        def accept(_):
            self.project=project
            self.tab(long)
            self.refresh('点击右侧「查找片段」试用光线主题' if long else '示例已载入。试试右侧剪辑指令，或单击时间线定位。')
        self.task('载入示例',lambda:project.add(paths),accept)

    def store(self,alternate=False):
        if self.busy:return
        target=None if alternate else self.project.path
        if not target:target=fd.asksaveasfilename(parent=self.root,title='保存工程',defaultextension='.jjcut',
                filetypes=[('镜间工程','*.jjcut')])
        if target:
            self.project.save(target)
            self.title()
            self.say('已保存工程，重开时请保留原素材   ·   '+str(target))

    def title(self):
        name=self.project.path.name if self.project.path else '未命名'
        self.root.title('镜间  /  '+name+(' *' if self.project.dirty else '')+'    ·    审片台 0.4')

    def load(self):
        if not self.can_leave():return
        path=fd.askopenfilename(parent=self.root,filetypes=[('镜间工程','*.jjcut')])
        def accept(p):
            self.project=p
            self.refresh('已恢复时间线和撤销记录。')
        if path:self.task('核验工程与源文件',lambda:Project.open(path),accept)

    def add(self):
        if self.busy:return
        paths=fd.askopenfilenames(parent=self.root,filetypes=[('MP4 视频','*.mp4')])
        index=len(self.project.rows)
        if paths:self.task('检查并导入视频',lambda:self.project.add(paths),lambda _:self.refresh('已加入时间线',index))

    def selected(self):
        check(self.bin.curselection(),'先在素材库选中视频')
        return self.bin.curselection()[0]

    def append(self):
        if not self.busy:
            self.project.full(self.selected())
            self.refresh('已加入时间线',len(self.project.rows)-1)

    def call(self,op,**kw):
        return self.project.call(op,version=self.project.version,**kw)

    def change(self,op,**kw):
        if self.busy:return
        self.call(op,**kw)
        i=kw['arg'] if kw.get('kind')=='move' else self.i
        self.refresh('时间线已更新   ·   Ctrl+Z 可撤销',i)

    def adjust(self,kind,arg=None):
        self.change('edit',kind=kind,i=self.i,arg=arg)

    def split_here(self):
        if self.project.rows:self.adjust('split',self.head-self.timeline[self.i]['start'])

    def reset_choices(self):
        self.request=None
        self.proposal.config(text='')
        self.apply_btn.config(state='disabled')
        self.picks=[]
        for c in self.cards.winfo_children():c.destroy()
        self.apply_theme.config(state='disabled')
        self.selection.config(text='优先读取同名字幕，可手动改选。')

    def refresh(self,msg='导入视频后，点击时间线定位，再分割或调整原片入出点。',i=0,head=None):
        self.review.reset()
        self.reset_choices()
        self.title()
        self.timeline=self.call('timeline')
        self.duration=self.timeline[-1]['end'] if self.timeline else 0
        self.total.config(text=f'{len(self.timeline)} 段   /   {self.duration/FPS:.2f} 秒   ·   30 fps     ')
        self.bin.delete(0,'end')
        for j,s in enumerate(self.project.sources):
            self.bin.insert('end',f" {j+1:02}  {Path(s['path']).name}   {s['frames']/FPS:.1f}s")
        self.say(msg)
        self.draw()
        if self.timeline:self.seek(head if head is not None else self.timeline[min(i,len(self.timeline)-1)]['start'])
        else:
            self.head=self.i=0
            self.picture.config(image='',text='从左侧「分层示例」开始\n\n或导入自己的 MP4')
            for w in [self.source_clock,self.info,self.timer]:w.config(text='')
            for w in [self.from_sec,self.to_sec]:fill(w,'')
            if self.project.sources:self.bin.select_set(0)

    def draw(self,event=None):
        c=self.canvas
        c.delete('all')
        if not self.duration:return
        w=c.winfo_width()-2
        for j,t in enumerate(self.timeline):
            s=t['clip']; l=1+w*t['start']/self.duration;r=1+w*t['end']/self.duration
            bg=('#286857','#395b83','#80556c','#75623c')[s['source']%4]
            c.create_rectangle(l,19,r-2,82,fill=bg,outline=MINT if j==self.i else BLACK,width=2)
            if r-l>52:
                c.create_text(l+4,9,anchor='w',text=f"{t['start']/FPS:.1f}s",fill=MUTED,font=(FONT,-11))
                rv=s.get('review')
                prefix=(rv['role']+' '+LABEL[rv['motion']]+'  ') if rv else ''
                title=str(j+1).zfill(2)+'    '+prefix+Path(self.project.sources[s['source']]['path']).name
                c.create_text(l+8,37,anchor='w',text=title[:max(2,int((r-l-18)/12))],fill=INK,font=(FONT,-14,'bold'))
                if r-l>128:c.create_text(l+8,63,anchor='w',text=f"{s['a']/FPS:.2f} – {s['b']/FPS:.2f} s",fill=INK,font=(FONT,-12))
        x=1+w*self.head/self.duration
        c.create_line(x,4,x,86,fill=GOLD,width=2)
        c.create_polygon(x-6,0,x+6,0,x,9,fill=GOLD)

    def scrub(self,event):
        if self.duration:self.seek(round((event.x-1)*self.duration/max(1,self.canvas.winfo_width()-2)))

    def seek(self,n):
        if self.busy or not self.duration:return
        self.head=max(0,min(n,self.duration-1))
        self.i=next(i for i,t in enumerate(self.timeline) if t['end']>self.head)
        t=self.timeline[self.i];s=t['clip']
        cursor=s['a']+self.head-t['start']
        src=self.project.sources[s['source']]
        self.bin.select_clear(0,'end');self.bin.select_set(s['source']);self.bin.see(s['source'])
        self.review.focus()
        mode='B  达芬奇' if self.review.show else 'A  原剪'
        self.info.config(text=f"  {mode}   ·   {self.i+1:02}   /   {Path(src['path']).name[:32]}      {'原声' if src['audio'] else '无声'}")
        self.source_clock.config(text='原片位置   '+CLOCK(cursor))
        self.timer.config(text=CLOCK(self.head))
        for w,k in [(self.from_sec,'a'),(self.to_sec,'b')]:fill(w,f'{s[k]/FPS:.4f}')
        self.draw()
        self.picture.config(image='',text='定位中…')
        remember=self.status.cget('text')
        def display(data):
            self.picture.image=tk.PhotoImage(data=data)
            self.picture.config(image=self.picture.image,text='')
            self.say(remember)
        if self.review.show:
            check(self.review.available(),'请重新读回返片')
            src,cursor=self.review.result,self.head
        size=(max(180,self.picture.winfo_width()//2*2),max(180,self.picture.winfo_height()//2*2))
        def fetch():
            if self.review.show:media.verify(src)
            return media.still(src,cursor,size)
        self.task('定位画面',fetch,display)

    def suggest(self):
        if self.busy:return
        self.reset_choices()
        val=self.instruction.get()
        proposal=self.call('suggest',text=val)
        self.request=(val,proposal)
        rows=proposal['rows']
        total=sum(c['b']-c['a'] for c in rows)/FPS
        self.proposal.config(text=f"待确认   {val}\n{len(self.timeline)} 段 → {len(rows)} 段    {self.duration/FPS:.2f} → {total:.2f} 秒")
        self.apply_btn.config(state='normal')
        self.say('尚未改动时间线。检查上方建议后，点「确认应用」。')

    def confirm(self):
        if self.busy:return
        check(self.request and self.instruction.get()==self.request[0],'指令已变化，请重新查看修改')
        p=self.request[1]
        self.project.call('confirm',version=p['version'],token=p['token'])
        self.refresh('指令已执行，可撤销。')

    def find(self,choose=False):
        if self.busy:return
        i=self.selected()
        side=Path(self.project.sources[i]['path']).with_suffix('.srt')
        indexed=str(i) in self.project.indices
        path=side if side.is_file() else None
        if choose or not (indexed or path):
            path=fd.askopenfilename(parent=self.root,filetypes=[('UTF-8 字幕','*.srt')])
            if not path:return
        term=self.keyword.get().strip()
        self.reset_choices()
        def display(rows):
            self.title()
            self.pick_version=(self.project.version,i,term)
            for j,r in enumerate(rows):
                value=tk.BooleanVar(self.root,r['rank']<=3)
                self.picks.append((value,r))
                title=f"{CLOCK(r['a'])} – {CLOCK(r['b'])}"
                tk.Checkbutton(self.cards,text=title,variable=value,command=self.count,bg=PANEL,fg=MINT,
                     selectcolor=BLACK,activebackground=PANEL,activeforeground=MINT,font=(FONT,-13)).pack(anchor='w')
                labeltext=f"推荐 {r['rank']} · 命中 "+' / '.join(r['words'])+'  ·  '+CLOCK(r['hit'])+'\n'+r['quote']
                l=text(self.cards,labeltext,INK,12,fill='x',padx=8,pady=(0,4))
                l.config(wraplength=256)
            self.scroller.yview_moveto(0)
            self.count()
            self.say('按字幕匹配，优先贴合检测到的镜头区间。勾选后替换时间线，可撤销。')
        self.task('建立字幕与镜头索引',lambda:self.project.topics(i,path,term),display)

    def count(self):
        self.chosen=[r for flag,r in self.picks if flag.get()]
        idx=self.project.indices[str(self.pick_version[1])]
        n=sum(r['b']-r['a'] for r in self.chosen)
        self.selection.config(text=f"检测到 {len(idx['cuts'])-1} 镜    ·    已选 {len(self.chosen)} 段   {n/FPS:.1f} 秒")
        self.apply_theme.config(state='normal' if n else 'disabled')

    def accept_theme(self):
        if self.busy:return
        v,i,term=self.pick_version
        check((self.project.version,self.selected(),self.keyword.get().strip())==(v,i,term),'主题或素材已变化，请重新查找')
        self.project.replace([dict(source=i,a=r['a'],b=r['b']) for r in self.chosen])
        self.refresh('已生成可编辑粗剪。点时间线定位，按 Ctrl+Z 可还原。')

    def play(self,shot=False):
        if self.busy or not self.duration:return
        p=self.project;v=p.version;a=self.head;b=min(a+180,self.duration)
        if shot:
            a=self.timeline[self.i]['start']
            b=min(a+180,self.timeline[self.i]['end'])
        source=self.review.result if self.review.show else p.sources[p.rows[0]['source']]
        def work():
            if self.review.show:
                check(self.review.available(),'返片过期')
                segment=media.preview([source],[dict(start=0,end=self.duration,clip=dict(source=0,a=0,b=self.duration))],a,b,v)
            else:
                segment=p.call('preview',version=v,start=a,end=b)
            check(p.version==v,'预览已过期')
            log=media.play(segment,source,self.volume)
            return segment,log
        def done(result):
            self.last_preview=result
            self.say(f'已预览 {CLOCK(a)} – {CLOCK(b)}，Esc 可提前结束播放。')
        self.task('播放原声区间，Esc 关闭',work,done)

    def deliver(self):
        if self.busy:return
        check(self.duration,'请先导入视频')
        if any('review' in c for c in self.project.rows) and not messagebox.askokcancel('导出原剪 A',
                '仅导出 A 剪辑和原声。达芬奇运镜请用交接目录的 ResolveReview.mp4。是否继续导出 A？',parent=self.root):return
        target=fd.asksaveasfilename(parent=self.root,defaultextension='.mp4',filetypes=[('MP4 视频','*.mp4')])
        if not target:return
        def done(path):
            self.output=path
            self.say('已导出   ·   '+str(path))
        self.task('正在导出视频，请稍候',lambda:self.call('export',target=target),done)


def main():
    root=tk.Tk()
    ui=Desk(root)
    for name in ('ffmpeg','ffprobe','ffplay'):
        try:media.tool(name)
        except ValueError as e:
            messagebox.showerror('需要完整的 FFmpeg',str(e),parent=root)
            break
    root.mainloop()
