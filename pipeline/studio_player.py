"""Embedded Windows review monitor. Output-frame positions are always zero-based."""
from concurrent.futures import ThreadPoolExecutor
import subprocess
import time
import tkinter as tk
from . import cut_media as media
from .workspace_widgets import MINT, row, text, btn
BLACK='#101820'


class Monitor:
    def __init__(self,parent):
        self.parent = parent
        self.pool = ThreadPoolExecutor(1)
        self.epoch = 0
        self.video = self.audio = self.future = None
        self.frame = tk.IntVar()
        self.clock = text(parent,'',MINT,15)
        self.screen = tk.Label(parent,bg=BLACK,bd=0,width=1,height=1,cursor='hand2')
        self.size=(480,432)
        self.screen.bind('<Configure>',self.fit)
        self.resize_id=None
        self.screen.pack(fill='both',expand=True,pady=6)
        self.bar = tk.Scale(parent,orient='horizontal',variable=self.frame,showvalue=False,
                            highlightthickness=0,bg=MINT,troughcolor='#e8e7f2',activebackground=MINT,
                            bd=0,sliderlength=14,command=self.scrub)
        self.bar.pack(fill='x')
        controls = row(parent,pady=8)
        self.toggle = btn(controls,'▶ 播放',self.play,True)
        btn(controls,'−1 帧',lambda:self.seek(self.frame.get()-1))
        btn(controls,'+1 帧',lambda:self.seek(self.frame.get()+1))
        btn(controls,'回开头',lambda:self.seek(0))
        self.screen.bind('<Button-1>',lambda *event:self.play())
        self.screen.bind('<Destroy>',lambda *event:self.close())

    def fit(self,event):
        if self.resize_id:
            self.screen.after_cancel(self.resize_id)
        def refresh():
            self.resize_id=None
            if self.video is None and hasattr(self,'src') and self.frame is not None:
                self.seek(self.frame.get())
        self.resize_id=self.screen.after(150,refresh)

    def dimensions(self):
        w,h=self.screen.winfo_width(),self.screen.winfo_height()
        return (max(4,min(1440,w)//2*2),max(4,min(960,h)//2*2))

    def load(self,path,start,end,at=None):
        self.stop()
        self.src = dict(path=str(path))
        self.start,self.end = start,end
        self.bar.configure(from_=start,to=end-1)
        self.seek(start if at is None else at)

    def stop(self):
        self.epoch += 1
        if self.future:
            self.future.cancel()
        for p in (self.video,self.audio):
            if p and p.poll() is None:
                p.terminate()
        self.video = self.audio = None
        if self.toggle.winfo_exists():
            self.toggle.configure(text='▶ 播放')

    def close(self):
        if self.frame is None:
            return
        self.stop()
        if self.resize_id:self.screen.after_cancel(self.resize_id)
        self.frame = self.photo = None
        self.pool.shutdown(wait=False,cancel_futures=True)

    def display(self,frame):
        self.displayed = frame
        self.frame.set(frame)
        self.clock.configure(text=f'{media.clock(frame)}   /   {media.clock(self.end)}     ·     {frame/30:.2f} 秒')

    def scrub(self,value):
        if int(value)!=self.displayed:
            self.seek(int(value))

    def seek(self,n):
        self.stop()
        n = min(self.end-1,max(self.start,n))
        self.display(n)
        epoch = self.epoch
        def fetch():
            if epoch==self.epoch:
                self.wait(self.pool.submit(media.still,self.src,n,self.dimensions()),epoch,None)
        self.parent.after(55,fetch)

    def wait(self,future,epoch,callback):
        self.future = future
        def ready():
            if self.epoch!=epoch:
                return
            if not future.done():
                self.parent.after(6,ready)
                return
            try:
                data = future.result()
                if callback:
                    callback(data)
                else:
                    self.paint(data)
            except Exception as exc:
                self.stop()
                self.clock.configure(text=str(exc)[:60])
        ready()

    def paint(self,data):
        self.photo = tk.PhotoImage(data=data)
        self.screen.configure(image=self.photo)

    def play(self):
        if self.video:
            self.seek(self.frame.get())
            return
        self.stop()
        epoch = self.epoch
        first = self.frame.get()
        if first==self.end-1:
            first = self.start
        w,h=self.dimensions()
        args = media.seek(self.src,first)
        flags = dict(creationflags=subprocess.CREATE_NO_WINDOW,stderr=subprocess.DEVNULL)
        self.video = subprocess.Popen([media.tool('ffmpeg'),'-v','error','-nostdin',*args,
            '-an','-vf',f'fps=15,scale={w}:{h}:force_original_aspect_ratio=decrease,'
            f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:0x101820,format=rgb24',
            '-frames:v',str((self.end-first+1)//2),'-f','rawvideo','pipe:1'],stdout=subprocess.PIPE,**flags)
        self.toggle.configure(text='Ⅱ 暂停')
        def read(n):
            if self.epoch!=epoch:
                return
            if n>=self.end:
                self.stop()
                self.display(self.end-1)
                return
            self.wait(self.pool.submit(self.video.stdout.read,w*h*3),epoch,lambda data:show(n,data))
        def show(n,data):
            if not data:
                self.stop()
                return
            if n==first:
                self.audio = subprocess.Popen([media.tool('ffplay'),'-v','error','-nodisp','-autoexit',
                        '-volume','45','-ss',str(first/30),'-t',str((self.end-first)/30),
                        self.src['path']],**flags)
                self.started = time.monotonic()
            self.display(n)
            self.paint(f'P6\n{w} {h}\n255\n'.encode()+data)
            delay = self.started+(n+2-first)/30-time.monotonic()
            self.parent.after(max(1,round(delay*1000)),lambda:read(n+2))
        read(first)
