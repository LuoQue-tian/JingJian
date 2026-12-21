"""Small local production entry. Only structured, validated inputs reach the offline executor."""
import os,threading,queue,sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
from . import agent_production as ag,voiceflow as wf
from .desk_widgets import BG,PANEL,INK,MUTED,MINT,label,button
LABELS={'brief':'核对输入','score':'制作配乐','script':'生成发音','voice':'合成配音','caption':'字幕时码','board':'制作分镜','motion':'渲染镜头','fx':'提取音效','mix':'混音','subtitles':'双语字幕','assembly':'合片','review':'检查画面','handoff':'达芬奇交接','acceptance':'核对文件'}
def parse(word,body):
    return dict(word=word.strip(),lines=[[v.strip() for v in s.split('|')] for s in body.splitlines() if s.strip()])
class App:
    def __init__(self,r):
        self.r=r;self.busy=False;self.events=queue.Queue();self.folder=None
        self.examples=wf.read(wf.HOME/'agent-examples.json')
        r.title('镜间   /   新题制作');r.geometry('930x690');r.minsize(800,620);r.configure(bg=BG)
        main=tk.Frame(r,bg=BG);main.pack(fill='both',expand=True,padx=32,pady=22)
        def row():
            frame=tk.Frame(main,bg=BG);frame.pack(fill='x',pady=8);return frame
        label(main,'镜间    /    英语短片制作',MINT,18).pack(fill='x')
        label(main,'本机内审   ·   配音、动效、双语字幕、混音与达芬奇交接包   ·   不自动发布',MUTED).pack(fill='x',pady=5)
        bar=row()
        self.controls=[button(bar,'示例一   遮挡',lambda:self.example(0)),button(bar,'示例二   节奏',lambda:self.example(1))]
        from .director_desk import show
        self.controls.append(button(bar,'新题编导',lambda:show(r)))
        label(main,'英文单词').pack(fill='x')
        self.word=tk.Entry(main,bg=PANEL,fg=INK,insertbackground=INK,font=('Georgia',18),relief='flat')
        self.word.pack(fill='x',ipady=7,pady=(4,12))
        label(main,'一行一个镜头，按顺序填    英文配音 | 中文小字幕 | 英文画面短语').pack(fill='x')
        label(main,'支持 2 至 8 行。每行英文最多 60 个字符，中文最多 20 个字符，画面短语最多 28 个字符。',MUTED,10).pack(fill='x')
        self.body=tk.Text(main,bg=PANEL,fg=INK,insertbackground=INK,font=('Microsoft YaHei UI',11),wrap='word',height=8,padx=12,pady=10,spacing3=7,relief='flat',undo=True)
        self.body.pack(fill='both',expand=True,pady=8)
        actions=row()
        self.controls.extend([button(actions,'制作或继续',self.launch,True),button(actions,'仅检查计划',lambda:self.launch(True))])
        self.edit=button(actions,'逐镜改字幕',self.edit_captions)
        self.edit.config(state='disabled')
        self.open=button(actions,'打开交接目录',self.show)
        self.open.config(state='disabled')
        self.progress=ttk.Progressbar(main,maximum=100);self.progress.pack(fill='x',pady=8)
        self.info=label(main,'加载示例后可以直接制作。',MINT);self.info.config(wraplength=730);self.info.pack(fill='x')
        label(main,'中断后输入相同内容再点制作，已完成的任务会校验后复用。修改内容会生成独立版本。',MUTED,10).pack(fill='x',pady=(5,0))
        self.example(0);self.poll()
        r.protocol('WM_DELETE_WINDOW',self.close)
    def close(self):
        if self.busy:messagebox.showinfo('正在处理','请等待当前步骤完成。意外退出时可用相同输入恢复。')
        else:self.r.destroy()
    def example(self,i):
        s=self.examples[i];self.word.delete(0,'end');self.word.insert(0,s['word'])
        self.body.delete('1.0','end');self.body.insert('1.0','\n'.join(' | '.join(x) for x in s['lines']))
        self.info.config(text='示例已载入，可直接修改。');self.open.config(state='disabled');self.progress['value']=0
        self.edit.config(state='disabled')
    def edit_captions(self):
        from .subtitle_desk import Editor
        child=tk.Toplevel(self.r)
        try:Editor(child,ag.ROOT,self.folder.name)
        except Exception as exc:
            child.destroy()
            messagebox.showerror('无法打开草稿',str(exc),parent=self.r)
    def show(self):
        if self.folder and self.folder.is_dir() and self.folder.resolve().is_relative_to(ag.ROOT.resolve()):os.startfile(str(self.folder))
    def launch(self,only=False):
        if self.busy:return
        content=parse(self.word.get(),self.body.get('1.0','end'))
        self.busy=True;self.progress['value']=0;self.info.config(text='正在核对素材、配音环境和镜头时长…')
        for control in [*self.controls,self.word,self.body,self.open,self.edit]:control.config(state='disabled')
        def worker():
            try:
                kind={'veil':'遮挡','beat':'节奏','focus':'聚焦'}[ag.choose(content)]
                if only:
                    p=ag.plan(content)
                    self.events.put(('done',f"{kind}图解   ·   {len(p['brief']['shots'])} 镜   ·   {p['brief']['duration']} 秒   ·   {len(p['nodes'])} 项本机任务",None))
                else:
                    def update(state,n,total,current):
                        self.events.put(('progress',100*n/total,f"{n} / {total}    "+LABELS.get(current.split('/')[0],current)+'    '+current))
                    result=ag.run(content,progress=update)
                    hits=sum(x['status']=='hit' for x in result['nodes'])
                    self.events.put(('done',f"已完成 {result['topic']}   ·   {result['duration']} 秒   ·   复用 {hits} 项   ·   交接目录内有 MP4 和时间线",ag.ROOT/result['package']))
            except Exception as e:self.events.put(('error',str(e)[:170],None))
        threading.Thread(target=worker,daemon=True).start()
    def poll(self):
        while not self.events.empty():
            event,a,b=self.events.get()
            if event=='progress':self.progress['value']=a;self.info.config(text=b)
            else:
                self.busy=False
                for control in [*self.controls,self.word,self.body]:control.config(state='normal')
                self.info.config(text=('请检查输入或依赖。'+a) if event=='error' else a)
                self.folder=b
                if b:self.open.config(state='normal');self.edit.config(state='normal');self.progress['value']=100
        self.r.after(150,self.poll)
if __name__=='__main__':
    root=tk.Tk()
    if '--check' in sys.argv:root.withdraw()
    app=App(root)
    if '--check' in sys.argv:
        for i in [0,1]:
            app.example(i)
            assert parse(app.word.get(),app.body.get('1.0','end'))==app.examples[i]
        app.launch(True)
        phase=[0]
        def finish():
            if app.busy:root.after(100,finish);return
            print(app.info.cget('text'),flush=True)
            if phase[0]==0 and '31' in app.info.cget('text'):
                phase[0]=1
                app.launch()
                root.after(100,finish)
                return
            if phase[0]==1 and app.folder and (app.folder/'Periodic.mp4').is_file() and str(app.open.cget('state'))=='normal':
                print('DESK-PASS',flush=True);phase[0]=2
            root.destroy()
        root.after(100,finish);root.after(90000,root.destroy)
    root.mainloop()
    if '--check' in sys.argv and phase[0]!=2:raise SystemExit(1)
