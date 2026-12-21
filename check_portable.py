"""Local fixture acceptance via the same UI callbacks as the shipping program."""
import ctypes
from ctypes import wintypes as wt
import json
from pathlib import Path
import re
import struct
import subprocess
import time
import traceback
import tkinter as tk
from uuid import uuid4
from pipeline.cut_desk import Desk, fd, fill, media


def shot(top,out):
    # Print only this application's client area, never the desktop.
    user,gdi=ctypes.windll.user32,ctypes.windll.gdi32
    top.update()
    hwnd=top.winfo_id()
    w,h=top.winfo_width(),top.winfo_height()
    dc=user.GetDC(hwnd)
    buf=gdi.CreateCompatibleDC(dc)
    bmp=gdi.CreateCompatibleBitmap(dc,w,h)
    old=gdi.SelectObject(buf,bmp)
    try:
        if not user.PrintWindow(hwnd,buf,3):return
        header=struct.pack('<IiiHHIIiiII',40,w,-h,1,32,0,w*h*4,0,0,0,0)
        pixels=ctypes.create_string_buffer(w*h*4)
        if gdi.GetDIBits(buf,bmp,0,h,pixels,header,0):
            raw=struct.pack('<2sIHHI',b'BM',54+len(pixels),0,0,54)+header+pixels.raw
            subprocess.run([media.tool('ffmpeg'),'-v','error','-i','pipe:0','-frames:v','1',out],
                       input=raw,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    finally:
        gdi.SelectObject(buf,old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(buf)
        user.ReleaseDC(hwnd,dc)


def check_ui():
    folder=media.BASE/('Review-'+uuid4().hex[:7])
    folder.mkdir()
    evidence={}
    def record(msg):
        with (folder/'steps.txt').open('a',encoding='utf8') as f:f.write(msg+'\n')
    try:
        top=tk.Tk()
        desk=Desk(top)
        desk.volume=0
        top.update()
        def wait():
            deadline=time.monotonic()+270
            while True:
                top.update()
                if not desk.busy:break
                time.sleep(.035)
                assert time.monotonic()<deadline,'timeout'
            record(desk.status.cget('text'))
            assert not desk.error,desk.error
        def click(widget):
            assert widget['state']!='disabled',widget.cget('text')
            record(widget.cget('text'))
            widget.invoke()
            wait()
        def select(frame):
            # Locate the same frame as a click followed by fine stepping.
            desk.seek(frame)
            wait()
        def save(path):
            fd.asksaveasfilename=lambda **kw:str(path)
            click(desk.save)
            assert path.is_file()
        def reopen(path):
            rows=desk.project.rows
            click(desk.new)
            fd.askopenfilename=lambda **kw:str(path)
            click(desk.open)
            assert rows==desk.project.rows
        def show(name):
            click(desk.preview_btn)
            data,log=desk.last_preview
            path=folder/(name+'.mov')
            path.write_bytes(data.movie)
            evidence[name+'Monitor']=dict(start=data.start,end=data.end,volume=0,
                   av=re.findall(r'A-V:\s*([+\-0-9.]+)',log)[-5:])
            assert evidence[name+'Monitor']['av']
        def export(name):
            path=folder/(name+'.mp4')
            fd.asksaveasfilename=lambda **kw:str(path)
            click(desk.export)
            assert desk.output==path and path.is_file()
            v,a,_=media.probe(path)
            evidence[name]=dict(video=v['codec_name'],frames=int(v['nb_frames']),audio=a['codec_name'],
                        samples=int(a['duration_ts']),rows=desk.project.rows)
        # Substitute only native path selection. No replacement media or operation handlers.
        fd.askopenfilenames=lambda **kw:[str(media.BASE/'demo'/s) for s in ['Dawn.mp4','Dusk.mp4']]
        click(desk.import_btn)
        assert desk.duration==570
        click(desk.suggest_btn)
        assert desk.duration==570
        shot(top,folder/'editor.png')
        click(desk.apply_btn)
        assert desk.project.rows[0]['a']==60
        select(90)
        click(desk.split)
        assert len(desk.timeline)==3
        click(desk.right)
        assert desk.project.rows[0]['a']==150
        click(desk.delete)
        assert len(desk.timeline)==2
        path=folder/'双片.jjcut'
        save(path)
        reopen(path)
        click(desk.back)
        assert len(desk.timeline)==3
        click(desk.delete)
        assert desk.project.rows==[dict(source=0,a=60,b=150),dict(source=1,a=0,b=300)]
        select(60)
        show('edit')
        export('edit')
        save(path)
        click(desk.longdemo)
        click(desk.search)
        assert len(desk.picks)==3
        shot(top,folder/'theme.png')
        evidence['topic']={'hits':desk.chosen,'shots':len(desk.project.indices['0']['cuts'])-1}
        desk.picks[1][0].set(False)
        desk.count()
        assert len(desk.chosen)==2
        desk.picks[1][0].set(True)
        desk.count()
        click(desk.apply_theme)
        assert desk.duration==54*30
        assert [r['a'] for r in desk.project.rows]==[1920,9120,16320]
        select(540)
        fill(desk.from_sec,'305')
        click(desk.trim)
        assert desk.duration==53*30
        select(510)
        show('theme')
        path=folder/'主题.jjcut'
        save(path)
        reopen(path)
        assert desk.project.indices['0']['cues']
        export('theme')
        evidence['status']='PASS'
        (folder/'acceptance.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False),encoding='utf8')
        record('PASS')
        desk.close()
    except Exception:
        (folder/'failed.txt').write_text(traceback.format_exc(),encoding='utf8')
        raise
