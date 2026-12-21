"""Two original motion studies, drawn frame by frame. No network or player."""
import math,random,subprocess
from math import sin,cos,pi,exp
import numpy as np
from PIL import Image,ImageDraw,ImageOps,ImageFilter
from . import picture as pic
from .nocturne import font,ease,curve
C='#fff1d2'; GOLD='#ffc47a'; MINT='#91dece'; INK='#0a1923'
def mix(a,b,t):
    return tuple(int(x+(y-x)*t) for x,y in zip(a,b))
def label(im,x,y,s,size=22,color=C,f=0):
    ImageDraw.Draw(im).text((x,y),s,font=font(size,f),anchor='mm',fill=color)
def spaced(im,y,s,size=16,color=GOLD,gap=5):
    face=font(size,4)
    x=(720-face.getlength(s)-gap*(len(s)-1))/2
    d=ImageDraw.Draw(im)
    for c in s:
        d.text((x,y),c,font=face,fill=color,anchor='lm')
        x+=face.getlength(c)+gap
def center(im,s,x,y):
    im.paste(s,(int(x-s.width/2),int(y-s.height/2)),s)
def fit(s,size,width):
    while font(size).getlength(s)>width:size-=1
    return size
def leaf(d,x,y,a,l,col):
    dx,dy=cos(a)*l,sin(a)*l
    d.polygon([(x,y),(x+dx*.36-dy*.22,y+dy*.36+dx*.22),(x+dx,y+dy),(x+dx*.48+dy*.13,y+dy*.48-dx*.13)],col)
    d.line((x,y,x+dx*.78,y+dy*.78),'#456b61',1)

class Scene:
    def __init__(self,topic,s,path,shift):
        self.topic=topic.lower();self.warm=topic=='Resilient'
        self.k=['hook','reveal','roots','recall'].index(s['id'])
        self.shot=s;self.frames=s['seconds']*30;self.shift=shift
        self.atlas=Image.open(path).convert('RGBA')
        self.bg=self.backdrop()
        rng=random.Random(31)
        self.points=[(rng.randrange(720),rng.randrange(780),rng.random()) for _ in range(75)]
        if s['asset']=='prop.moon@1':self.moon=self.atlas.resize((212,212),Image.Resampling.LANCZOS)
        self.cover=Image.new('RGB',(720,1280),INK)
    def backdrop(self):
        y,x=np.mgrid[:1280,:720].astype('float32')
        r=np.hypot(x-360,y-550)
        a=np.exp(-r*r/135000)
        noise=np.random.default_rng(908).normal(0,1.95,a.shape)
        high=(39,91,82) if self.warm else (26,72,108)
        pix=np.stack([base+(peak-base)*a+noise for base,peak in zip((6,17,28),high)],axis=-1)
        im=Image.fromarray(np.clip(pix,0,255).astype('uint8'))
        if self.shot['asset']=='scene.night@1':
            # Only borrow the illustrated field. The D5 plate includes a prior episode's running head.
            field=self.atlas.convert('RGB').crop((0,110,720,1170)).resize(im.size,Image.Resampling.LANCZOS)
            im=Image.blend(im,field,.42)
        d=ImageDraw.Draw(im)
        for rad in (299,305,330):
            for j in range(4):
                d.arc((360-rad,553-rad,360+rad,553+rad),j*90+13,j*90+77,'#38595b' if self.warm else '#264966')
        for i in range(96):
            t=i*pi/48
            a=301 if i%4 else 293
            d.line((360+a*cos(t),553+a*sin(t),360+305*cos(t),553+305*sin(t)),'#607571')
        for y0 in [114,1194]:
            d.line((58,y0,662,y0),'#47605e')
            d.polygon([(352,y0),(360,y0-5),(368,y0),(360,y0+5)],GOLD)
        return im
    def type(self,im,word,y,progress,t,split=0,delay=0):
        size=fit(word,122 if self.warm else 107,607)
        face=font(size)
        start=(720-face.getlength(word))/2
        d=ImageDraw.Draw(im)
        for i,ch in enumerate(word):
            u=i/max(1,len(word)-1)
            x=start+face.getlength(word[:i])
            f=ease((progress-delay-u*.29)/.24)
            spring=0
            if self.warm:
                spring=sin(pi*u)*(1-f)*78-14*sin(f*pi*2)*u
                if self.k==2 and i<2:spring=0;f=1
                if self.k==3 and progress<delay:continue
            fill=GOLD if i<split else C
            y0=y+spring+12*(1-f)
            if self.warm:
                d.text((x,y0),ch,font=face,anchor='ls',fill=mix((35,72,67),(255,196,122) if i<split else (255,241,210),.12+.88*f))
            else:
                if self.k==3 and progress<delay:continue
                if f<.2:
                    d.text((x,y0),ch,font=face,anchor='ls',fill='#16344e',stroke_width=1,stroke_fill='#638498')
                else:
                    d.text((x,y0),ch,font=face,anchor='ls',fill=fill)
    def resilient(self,im,y,t,u):
        d=ImageDraw.Draw(im)
        if self.k==0:
            pressure=ease((u-.08)/.5)-.38*ease((u-.66)/.26)
            bend=100*pressure+5*sin(t*4)
            path=curve((30,y+145),(160,y+35),(365,y-176+bend),(624,y-123+1.55*bend),80)
            for j,(x,v) in enumerate(path[:-1]):
                d.line([(x,v),path[j+1]],'#d6ab68',max(2,14-j//6))
                if j in (14,23,34,44,51,64,74):
                    a=-1.2+.1*sin(j)+.48*pressure if j%2==0 else .49+.5*pressure
                    h=121-j*.76;dx,dy=h*cos(a),h*sin(a)
                    d.line((x,v,x+dx,v+dy),'#d5a672',3)
                    for part in (.36,.69,.95):
                        for side in (-1,1):
                            leaf(d,x+part*dx,v+part*dy,a+side*.84+.18*sin(t*5+j),36-j*.16,MINT if side==1 else '#6baf96')
            n=int(t*30)%840
            x,y0=path[55]
            x0=n%30*110;v0=n//30*100
            scarf=self.atlas.crop((x0,v0,x0+110,v0+100)).resize((130,118),Image.Resampling.LANCZOS).rotate(7*sin(3*t-.6)-9*pressure,expand=True,resample=Image.Resampling.BICUBIC)
            center(im,scarf,x,y0+4)
            for j in range(10):
                x=(t*165+89*j)%920-170
                v=y-170+(j*113)%348
                d.line(curve((x,v),(x+43,v-14),(x+68,v+9),(x+124,v+3)),fill='#6d9b93',width=1)
            label(im,360,y+240,'Bend or break?',47)
        else:
            f=ease((u-.1)/.54)
            if self.k==2:
                wing=self.atlas.resize((90,92)).rotate(-24+9*sin(t*3),expand=True)
                center(im,wing,360,y-174)
                label(im,360,y+171,'re  +  salire',46,GOLD)
                spaced(im,y+235,'BACK     /     JUMP',15,MINT)
            elif self.k==3:
                n=int(t*23.6)%20;a=n%5*570;b=n//5*340
                sprite=self.atlas.crop((a,b,a+570,b+340)).resize((185,110),Image.Resampling.LANCZOS)
                center(im,sprite,96+492*f,y-145+42*sin(f*2*pi)+6*sin(t*4))
                label(im,360,y+180,'to recover after a setback',35,MINT)
            else:
                spaced(im,y-162,'ADJECTIVE',16,MINT)
                label(im,360,y+188,'spring back',43,GOLD)
            for j in range(3):
                p=[]
                for l in range(121):
                    q=l/120
                    p.append((70+580*q,y+72+j*6+(1-ease((u-q*.29-.05)/.32))*72*sin(q*pi)+6*sin(t*3+q*pi*2)*sin(q*pi)))
                d.line(p,fill=['#cda576','#73948a','#376862'][j],width=2 if j==0 else 1)
            self.type(im,self.topic,y+33,u,t,2 if self.k==2 else 0,.23 if self.k==3 else .035)
    def signal(self,im,y,t,u):
        d=ImageDraw.Draw(im)
        pulse=sin(pi*((u*2.6)%1))**2 if (u*2.6)%1<.86 else 0
        if self.k==0:
            for j in range(5):
                r=55+(u*520+40*j)%200
                c=mix((19,53,78),(129,224,217),max(0,1-(r-55)/200)*pulse)
                d.ellipse((360-r,y-r,360+r,y+r),outline=c,width=2)
            for j in range(83):
                x=73+j*7
                h=1+78*exp(-((j-41)/14)**2)*pulse*(.45+.55*sin(j*3+t*8)**2)
                d.line((x,y-h,x,y+h),fill=GOLD if 33<j<49 else MINT,width=3)
            label(im,360,y+232,'Here. Gone. Back.',44)
            return
        if self.k==1:
            m=self.moon.copy();m.putalpha(m.getchannel('A').point(lambda v:v*(.38+.62*pulse)))
            center(im,m,360,y-158)
            label(im,360,y+196,'starting and stopping',39,MINT)
        if self.k==2:
            mask=self.atlas.resize((142,142))
            cut=Image.new('L',mask.size)
            ImageDraw.Draw(cut).ellipse((1,1,140,140),fill=45)
            mask.putalpha(cut)
            d.ellipse((289,y-224,431,y-82),outline=MINT,width=2)
            center(im,mask,360,y-153)
            spaced(im,y-151,'INTER',24,C,4)
            for j in range(2):
                for i in range(14):
                    x=115+326*j+i*12
                    h=8+44*(.5+.5*sin(t*4+j*pi))*(.4+.6*sin(i*.7)**2)
                    d.line((x,y-151-h,x,y-151+h),MINT,4)
            label(im,360,y+193,'between pulses',42,GOLD)
        if self.k==3:
            for x,v,r in self.points:
                w= (v+t*290*(1+r))%560
                if w<200 or w>362:
                    a=y+w-280
                    d.line((x,a,x-7,a+24*r),mix((20,53,79),(145,198,224),pulse),2)
            label(im,360,y+171,'rain',69,GOLD)
        self.type(im,self.topic,y+40,u,t,5 if self.k==2 else 0,.27 if self.k==3 else .04)
        for j in range(4):
            x=93+j*140
            d.line((x,y+82,x+105,y+82),GOLD if j==int(u*8)%4 else '#658b99',3)
    def frame(self,n):
        t=n/30;u=n/(self.frames-1)
        im=self.bg.copy();d=ImageDraw.Draw(im)
        for x,y,z in self.points:
            a=(x+14*sin(t*.9+z*14))%720
            b=158+(y-t*(4+8*z))%723
            d.ellipse((a,b,a+1+z,b+1+z),fill=mix((22,61,72),(229,196,125),z*.76))
        spaced(im,80,'ROOT STORIES     /     '+('03' if self.warm else '04'),14,MINT)
        still=im.copy()
        spaced(im,180,['THE QUESTION','THE WORD','THE ROOT','RECALL'][self.k],17)
        (self.resilient if self.warm else self.signal)(im,537+self.shift,t,u)
        for i in range(4):
            x=94+i*135
            d.line((x,915,x+120,915),'#426068',2)
            if i<=self.k:d.line((x,915,x+120*(u if i==self.k else 1),915),GOLD,3)
        spaced(im,1225,'VOCABULARY     /     '+str(self.k+1)+' OF 4',13,MINT)
        a=min(1,n/8,(self.frames-1-n)/8)
        return Image.blend(self.cover if (self.k==0 and n<8) or (self.k==3 and n>=self.frames-8) else still,im,ease(a)) if a<1 else im

def render(tmp,topic,s,path,shift):
    scene=Scene(topic,s,path,shift)
    p=subprocess.Popen([pic.FF,'-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','720x1280','-r','30','-i','-','-an',
        '-c:v','libx264','-threads','6','-preset','veryfast','-crf','13','-bf','0','-pix_fmt','yuv420p',tmp/'clip.mp4'],stdin=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        for i in range(scene.frames):p.stdin.write(scene.frame(i).tobytes())
    finally:
        p.stdin.close();p.wait()
    if p.returncode:raise ValueError('动效编码失败')
    pic.verify(tmp/'clip.mp4',dict(fps=[30,1]),scene.frames)
