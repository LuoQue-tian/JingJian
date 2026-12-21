"""Original motion-board and tones. No reference footage or online resources."""
from math import cos, sin, pi
from pathlib import Path
import subprocess
from uuid import uuid4
import wave

from . import cut_media as media

# Out of story order, including a decoy with the same word as the action beat.
ORDER = (4,1,5,0,3,2)
LINES = ('今天，能跑完一圈吗？','上次，第三个弯我就停了。','这次，不计时。',
         '过弯。再一步，越过白线。','明早，还来吗？','白线，刚刚刷好。')
SPANS = ((0,0),(.45,.65),(0,.04),(.04,1.05),(1.05,1.05),(0,0))


def point(t):
    r = 130
    d = (t%1)*(800+2*pi*r)
    if d<400:
        return 440+d,186
    if d<400+pi*r:
        theta = (d-400)/r
        return 840+r*sin(theta),316-r*cos(theta)
    if d<800+pi*r:
        return 840-(d-400-pi*r),446
    theta = (d-800-pi*r)/r
    return 440-r*sin(theta),316+r*cos(theta)


def board(i):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGB',(1280,720),'#102326')
    draw = ImageDraw.Draw(im)
    def label(x,y,s,size,color,face='msyh.ttc',anchor='mm'):
        draw.text((x,y),s,font=ImageFont.truetype(face,size),fill=color,anchor=anchor)
    cream, mint = '#f5e6c5','#89beb2'
    for r in (88,116,144,172):
        draw.rounded_rectangle((440-r,316-r,840+r,316+r),r,outline='#537777',width=2)
    draw.line((440,144,440,228),cream,width=4)
    label(640,85,'第 一 圈     /     4 0 0   M',21,mint)
    label(640,297,('起点','第三个弯','关掉秒表','最后一步','明早','施工中')[i],58,cream,'msyhbd.ttc')
    label(640,362,('START','THE BEND','OFF THE CLOCK','ONE MORE STEP','TOMORROW','CLOSED')[i],
          19,mint,'consola.ttf')
    label(640,576,LINES[i],36,cream)
    label(640,641,'镜间    ·    原创动态分镜',17,mint)
    return im


def build(root):
    import numpy as np
    from PIL import ImageDraw
    folder = Path(root)/'material'/uuid4().hex
    folder.mkdir(parents=True)
    mp4,srt,wav = [folder/('Track.'+ext) for ext in ('mp4','srt','wav')]
    captions = []
    with wave.open(str(wav),'wb') as audio:
        audio.setparams((1,2,48000,0,'NONE',''))
        for n,i in enumerate(ORDER):
            start = 8*n+1
            end = start+(4 if i==3 else 2)
            captions.append(f'{n+1}\n00:00:{start:02},000 --> 00:00:{end:02},000\n{LINES[i]}\n')
            t = np.arange(8*48000)/48000-1
            f = (220,164.81,246.94,329.63,440,110)[i]
            signal = np.zeros_like(t)
            for onset in ([0,1,2,3,4] if i==3 else [0,.8]):
                d = np.maximum(0,t-onset)
                signal += .16*np.sin(2*pi*f*d)*(1-np.exp(-40*d))*np.exp(-4*d)
            audio.writeframes((signal*32767).astype('<i2').tobytes())
    srt.write_text('\n'.join(captions),encoding='utf8')
    args = [media.tool('ffmpeg'),'-v','error','-f','rawvideo','-pixel_format','rgb24',
            '-video_size','1280x720','-framerate','30','-i','pipe:0','-i',wav,
            '-c:v','libx264','-threads','4','-preset','veryfast','-crf','14',
            '-pix_fmt','yuv420p','-c:a','aac',mp4]
    with subprocess.Popen(args,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as enc:
        for i in ORDER:
            base = board(i)
            a,b = SPANS[i]
            for k in range(240):
                frame = base.copy()
                draw = ImageDraw.Draw(frame)
                t = a+(b-a)*max(0,min(1,(k-30)/(144 if i==3 else 53)))
                if t>a:
                    draw.line([point(a+(t-a)*j/360) for j in range(361)],'#ef784f',width=6)
                x,y = point(t)
                draw.ellipse((x-10,y-10,x+10,y+10),'#ffbb6a')
                enc.stdin.write(frame.tobytes())
    if enc.returncode:
        raise ValueError('分镜素材编码失败')
    return mp4,srt
