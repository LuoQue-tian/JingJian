"""Local diagram layouts. The direction is part of the locked storyboard, never an executable expression."""
import math,subprocess,random
from PIL import Image,ImageDraw,ImageFilter
from . import film_art as art, picture as pic
from .nocturne import font,ease
from math import pi,sin,cos,exp
INK='#0b202f';CREAM='#fff0d0';GOLD='#ffca73';JADE='#98ddcc'
LAYOUTS={'guide':('character.guide@1','sfx.glow@1'),'flight':('character.moth@1','sfx.wing@1'),'veil':('prop.moon@1','sfx.wing@1'),'beat':('texture.frost@1','sfx.chime@1'),'focus':('prop.moon@1','sfx.glow@1')}
def fit(line,size,width):
    while font(size).getlength(line)>width and size>=32:size-=1
    if size<32:raise ValueError('标题太长，请缩短关键词')
    return size
def create(topic,shot,asset,count):
    if 'cast' in shot:
        from .flight import Flight
        return Flight(topic,shot,asset,count)
    return Scene(topic,shot,asset,count)


class Scene:
    def __init__(self,topic,s,asset,count):
        self.topic=topic
        self.n=s['seconds']*30
        self.mode,self.title=s['direction'].split('|',1)
        self.index=int(s['id'][1:]);self.count=count
        self.bg=Image.new('RGB',(720,1280),INK)
        d=ImageDraw.Draw(self.bg)
        for i in range(720,0,-2):
            d.ellipse((360-i,420-i,360+i,420+i),fill=art.mix((9,25,39),(21,83,95),(1-i/720)**1.4))
        rng=random.Random(52)
        for _ in range(185):
            x,y=rng.randrange(720),rng.randrange(142,820)
            d.ellipse((x,y,x+1,y+1),rng.choice(['#3f727f','#426b71','#778f84']))
        for y in [108,1163]:
            d.line((63,y,657,y),'#45626c')
            d.polygon([(354,y),(360,y-4),(366,y),(360,y+4)],GOLD)
        art.spaced(self.bg,74,'FIELD NOTES     /     ENGLISH',14,JADE,4)
        art.spaced(self.bg,1192,f'{self.index:02d}     /     {self.count:02d}',13,JADE,3)
        self.art=Image.open(asset).convert('RGBA')
        if self.mode=='veil':
            self.cloud=Image.new('RGBA',(590,284))
            dd=ImageDraw.Draw(self.cloud)
            for i in range(14):
                x=65+i*36;r=44+85*sin(i*pi/13)**2
                dd.ellipse((x-r,132-r*.86,x+r,154+r*.74),fill=(79,128,143,245))
            self.cloud=self.cloud.filter(ImageFilter.GaussianBlur(17))
        self.size=fit(topic,105,618);self.subsize=fit(self.title,47,580)
    def frame(self,n):
        u=n/(self.n-1);t=n/30
        im=self.bg.copy();d=ImageDraw.Draw(im,'RGBA')
        if self.mode=='beat':
            tex=self.art.resize((392,392),Image.Resampling.BILINEAR)
            mask=Image.new('L',tex.size)
            ImageDraw.Draw(mask).ellipse((0,0,391,391),fill=34)
            im.paste(tex,(164,187),mask)
            phase=3*u
            d.line((74,382,646,382),'#67868b',2)
            for i in range(3):
                x=167+i*193
                for j in range(78):
                    q=(j-39)*2
                    h=(3+115*exp(-abs(q/27)**1.7)*(.45+.55*cos(q*.47)**2))*(1 if self.index%2==0 else .18+.82*exp(-((phase-i-.5)*3.4)**2))
                    d.line((x+q,382-h,x+q,382+h),GOLD if phase>i+.5 else JADE,2)
                d.line((x,536,x,565),CREAM,2)
                if i<2:d.line((x,550,x+193,550),'#769894',2)
                a=phase-i-.5
                if 0<a<.58:
                    r=35+a*176
                    d.ellipse((x-r,382-r,x+r,382+r),outline=(255,211,138,int(210*(1-a/.58))),width=3)
            xx=71+579*u
            d.line((xx,222,xx,526),'#ffe7b5',2)
            d.polygon([(xx-6,212),(xx+6,212),(xx,222)],GOLD)
        else:
            size=int(248+15*ease(u))
            for i in (172,181,218):
                d.arc((360-i,380-i,360+i,380+i),30*t+i,30*t+i+271,'#547d81',2)
            art.center(im,self.art.resize((size,size),Image.Resampling.LANCZOS),360,380)
            if self.mode=='veil':
                x=-300+1340*(ease(u) if self.index==1 else .5*ease(min(1,u*1.55)) if self.index%2==0 else .5+.5*ease(max(0,u*1.55-.55)))
                art.center(im,self.cloud,x,398+22*sin(2*pi*u))
            else:
                a=2*pi*ease(u)-pi/2
                x,y=360+181*cos(a),380+181*sin(a)
                d.ellipse((x-8,y-8,x+8,y+8),GOLD)
        s=self.topic;face=font(self.size);x=(720-face.getlength(s))/2
        for j,ch in enumerate(s):
            a=ease((t-.24*j/max(1,len(s)-1))/.38)
            d.text((x+face.getlength(s[:j]),730+15*(1-a)),ch,font=face,anchor='ls',fill=(255,237,199,int(255*a)))
        art.label(im,360,829,self.title,self.subsize,GOLD)
        d.line((86,909,634,909),'#3f5968',2)
        d.line((86,909,86+548*(self.index-1+u)/self.count,909),JADE,3)
        a=ease(min(n,self.n-1-n)/7)
        return Image.blend(self.bg,im,a) if a<1 else im
    def encode(self,path):
        with subprocess.Popen([pic.FF,'-nostdin','-v','error','-f','rawvideo','-s','720x1280','-pix_fmt','rgb24','-framerate','30','-i','pipe:0',
             '-an','-c:v','libx264','-crf','13','-threads','5','-preset','veryfast','-bf','0','-pix_fmt','yuv420p',path],stdin=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as p:
            for i in range(self.n):p.stdin.write(self.frame(i).tobytes())
        if p.returncode:raise ValueError('无字镜头生成失败')
        pic.verify(path,dict(fps=[30,1]),self.n)
