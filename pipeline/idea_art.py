"""Original illustrated motion plates. Coordinates are normalized to the frame."""
from functools import lru_cache
from math import sin,cos
import random
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from .desk_core import check

# Zenith / horizon / near / light. The palette of a plate is separate from its lettering.
PALETTES={
    'EDITORIAL':('#425674','#ffba87','#182538','#fff3c6'),
    'CINEMATIC':('#131d3c','#b06b66','#101424','#ffe6ac'),
    'INK':('#6b807c','#ebdec3','#192f32','#b4422c'),
    'DARK-TECH':('#050d23','#35658a','#09182c','#ffcd75'),
    'KINETIC':('#37172d','#fc7454','#210f24','#ffcf70')}


@lru_cache(maxsize=40)
def font(size,bold=False):
    return ImageFont.truetype('msyhbd.ttc' if bold else 'msyh.ttc',size)


def split(line,f,width):
    rows=['']
    for c in line:
        if f.getlength(rows[-1]+c)>width:
            rows.append('')
        rows[-1]+=c
    return rows


def color(hexcode):
    return np.array(list(bytes.fromhex(hexcode[1:])),float)


class Plate:
    def __init__(self,draft,index):
        self.shot=draft['shots'][index]
        self.scene=self.shot['scene']
        self.vert=draft['ratio']=='竖屏'
        self.w,self.h=w,h=(720,1280) if self.vert else (1280,720)
        self.scale=min(w,h)
        self.index=index
        self.caption=split(self.shot['line'],font(36),w*.79)
        check(len(self.caption)<=3,f'第 {index+1} 镜文字太长，请缩短')
        self.heading=draft['title'] if index==0 else self.shot['word']
        self.emblem=self.scene=='题字' and index>0
        self.size=next((s for s in range(67,24,-2) if font(s,True).getlength(self.heading)<w*.77),0)
        check(self.size,f'第 {index+1} 镜标题过长')
        self.mode=draft['reference']['style']['id']
        sky,gold,self.dark,self.light=PALETTES[self.mode]
        self.ink=color(self.dark)
        self.tint=color(gold)
        self.rng=random.Random(347+index)
        self.sun=(.68 if index%2==0 else .31)*w
        self.y=h*(.42 if self.vert else .40)
        x,y=np.meshgrid(np.arange(w)/w,np.arange(h)/h)
        v=np.minimum(1,abs(y-.57)*1.78)**.72
        field=self.tint*(1-v[:,:,None])+color(sky)*v[:,:,None]
        glow=np.exp(-(((x*w-self.sun)/w)**2+((y*h-self.y)/h)**2)*13)
        field+=glow[:,:,None]*np.array([36,28,18])
        field*=1-.25*((x-.5)**2+(y-.5)**2)[:,:,None]
        field+=np.random.default_rng(8).normal(0,2,(h,w,1))
        self.sky=Image.fromarray(field.clip(0,255).astype('uint8'))
        if self.scene=='月食光路':
            self.sky=Image.fromarray((field*.24).clip(0,255).astype('uint8'))
        self.sky_draw()
        self.land=Image.new('RGBA',(w,h))
        self.landscape()
        if self.scene not in ('月食','日食','月食光路'):
            self.sky.paste(self.land,(0,0),self.land)
        self.type=Image.new('RGBA',(w,h))
        g=ImageDraw.Draw(self.type)
        # Contrast is fixed in screen space, independent of the moving layers.
        for j in range(h):
            alpha=int(210*max(0,(j/h-.57)/.43)**.72+103*max(0,1-j/h/.33))
            if alpha:g.line((0,j,w,j),fill=(7,14,26,alpha))
        if self.emblem:
            g.rectangle((w*.13,h*.31,w*.87,h*.61),fill=(15,26,40,202))
        g.text((w*.5,h*.46) if self.emblem else (w*.105,h*.192),self.heading,
               font=font(self.size,True),anchor='mm' if self.emblem else 'lm',
               fill='#fff6df',stroke_width=1,stroke_fill='#47434a')
        if not index and self.shot['word']!=self.heading:
            label=self.shot['word']
            g.text((w*.108,h*.279),label,font=font(23,True),anchor='lm',fill='#fff8ea',
                   stroke_width=1,stroke_fill='#47434a')
        g.line((w*.106,h*.112,w*.106+47,h*.112),fill=self.light,width=4)
        for j,row in enumerate(self.caption):
            g.text((w/2,h*(.776 if self.vert else .82)+46*(j-(len(self.caption)-1)/2)),
                   row,font=font(36),anchor='mm',fill='#fff6e6',stroke_width=2,stroke_fill='#152031')

    def sky_draw(self):
        g=ImageDraw.Draw(self.sky,'RGBA')
        w,h=self.w,self.h
        for _ in range(85):
            x,y=self.rng.random()*w,self.rng.uniform(0,.38)*h
            g.ellipse((x,y,x+1,y+1),fill=(255,251,222,100))
        if self.scene not in ('月食','日食','月食光路'):
            x,y,r=self.sun,self.y,70
            g.ellipse((x-r,y-r,x+r,y+r),self.light)
            for _ in range(48):
                x,y=self.rng.random()*w,self.rng.uniform(.25,.52)*h
                g.ellipse((x-90,y,x+110,y+self.rng.randint(1,4)),fill=(255,223,186,22))

    def landscape(self):
        w,h=self.w,self.h
        g=ImageDraw.Draw(self.land)
        seed=self.rng
        for i in range(4):
            pts=[]
            z=seed.random()*9
            shade=tuple((self.ink*(.42+i*.15)+self.tint*(.58-i*.15)).astype(int))
            for x in range(0,w+4,3):
                z=z*.92+seed.uniform(-2,2)
                y=h*(.45+i*.035+.048*sin(9*x/w+4*i)+.028*cos(x/37+i)+.01*sin(x/12))+z
                pts.append((x,int(y)))
            g.polygon(pts+[(w,h),(0,h)],shade)
        if self.scene in ('列车','孤舟','山河','灯火','流星','信笺','题字'):
            edge=int(h*.602)
            for j in range(edge,h):
                shade=tuple((self.ink+(self.tint-self.ink)*.32*(1-(j-edge)/(h-edge))).astype(int))
                g.line((0,j,w,j),shade)
            for _ in range(1100):
                y=seed.randint(edge,h-1)
                x=seed.gauss(self.sun,35+(y-edge)*.36) if seed.random()<.42 else seed.random()*w
                shade=self.ink+(self.tint-self.ink)*seed.uniform(.22,.85 if abs(x-self.sun)<100 else .4)
                g.line((x,y,x+seed.randint(3,39),y),tuple(shade.astype(int)),seed.choice([1,1,2]))
        if self.scene=='灯火':
            for _ in range(60):
                x=seed.randint(-40,w)
                top=int(h*seed.uniform(.325,.57))
                g.rectangle((x,top,x+56,h*.63),self.dark)
                for yy in range(top+8,int(h*.61),13):
                    for xx in range(x+6,x+53,10):
                        if seed.random()<.28:g.rectangle((xx,yy,xx+3,yy+5),self.light)
        if self.scene=='列车':
            base=h*.54
            g.rectangle((0,base,w,base+12),self.dark)
            for x in range(0,w+180,120):
                g.polygon([(x,base),(x+16,base),(x+11,h*.70),(x+4,h*.70)],self.dark)
                g.line((x,base+12,x+60,base+44,x+120,base+12),self.dark,4)
                g.line((x,base,x,base-92,x+15,base-92),self.dark,3)
                g.line((x,base-85,x+120,base-85),self.dark,1)

    def eclipse(self,im,t):
        w,h=self.w,self.h
        g=ImageDraw.Draw(im)
        x0,x1,x2=[int(j*w) for j in (.18,.5,.79)]
        cy=int(.49*h)
        g.polygon([(x1,cy-45),(w,cy-19),(w,cy+19),(x1,cy+45)],'#081124')
        for j in range(-2,3):
            y=cy+j*18
            g.line((x0+68,y,x1-62,y),'#d29c53',2)
            g.polygon([(x1-60,y),(x1-70,y-4),(x1-70,y+4)],'#d29c53')
        g.ellipse((x0-63,cy-63,x0+63,cy+63),'#ffce6c')
        g.ellipse((x1-45,cy-45,x1+45,cy+45),'#2b73a6')
        g.pieslice((x1-45,cy-45,x1+45,cy+45),-90,90,'#1d395c')
        g.arc((x1-45,cy-45,x1+45,cy+45),96,264,'#84d3da',3)
        y=int(cy-(1-t)*104)
        shade=tuple((color('#f7e9d8')+(color('#b35e44')-color('#f7e9d8'))*min(1,max(0,(y-cy+50)/40))).astype(int))
        g.ellipse((x2-18,y-18,x2+18,y+18),shade)
        for x,name in zip((x0,x1,x2),('太阳','地球','月球')):
            g.text((x,cy+89),name,font=font(24),anchor='mm',fill='#fff0d9')
        g.text((w*.5,h*.68),'位置示意 · 未按比例绘制',font=font(18),anchor='mm',fill='#dfdace')

    def frame(self,t):
        w,h=self.w,self.h
        im=self.sky.copy()
        g=ImageDraw.Draw(im)
        e=t*t*(3-2*t)
        if self.scene=='月食光路':
            self.eclipse(im,e)
        elif self.scene in ('月食','日食'):
            x,y,r=int(self.sun),int(self.y),92
            g.ellipse((x-r,y-r,x+r,y+r),'#ffe3b9')
            cx=x+int(206*(1-e))
            mask=Image.new('L',(w,h))
            ImageDraw.Draw(mask).ellipse((x-r,y-r,x+r,y+r),255)
            shadow=Image.new('L',(w,h))
            ImageDraw.Draw(shadow).ellipse((cx-112,y-112,cx+112,y+112),255)
            if self.scene=='月食':shadow=shadow.filter(ImageFilter.GaussianBlur(10))
            from PIL import ImageChops
            im.paste('#922f1c' if self.scene=='月食' else '#141624',(0,0,w,h),ImageChops.multiply(mask,shadow))
            im.paste(self.land,(0,0),self.land)
        elif self.scene=='列车':
            y=h*.54-2
            for j in range(6):
                x=int(w*(.19+t*.99)-j*175)
                if x>w or x<-174:continue
                g.rounded_rectangle((x,y-43,x+171,y),8,self.dark)
                for k in range(9):
                    a=x+8+k*17
                    g.rectangle((a,y-33,a+11,y-19),fill=self.light if (k+j)%5 else '#996549')
                g.line((x,y-10,x+168,y-10),'#b25a41',3)
                if not j:g.ellipse((x+160,y-12,x+166,y-6),'#fff5b4')
        elif self.scene=='孤舟':
            x=int(w*(.49+.12*t))
            y=int(h*.672+2*sin(t*9))
            g.polygon([(x-78,y-8),(x+68,y-6),(x+46,y+9),(x-57,y+9)],self.dark)
            g.line((x,y-5,x,y-114),self.dark,3)
            g.polygon([(x+3,y-108),(x+53,y-17),(x+3,y-11)],'#e4b77c')
            g.line((x-112,y+12,x+59,y+12),'#d9a97e',2)
        elif self.scene=='信笺':
            paper=Image.new('RGBA',(302,184))
            p=ImageDraw.Draw(paper)
            p.rectangle((1,1,300,183),'#ebd5af',outline='#cbb38e',width=3)
            p.line((4,179,150,65,298,179),'#b69271',2)
            p.polygon([(1,1),(300,1),(150,110)],'#fff1d2')
            p.ellipse((132,90,168,126),'#a73726')
            p.ellipse((137,95,163,121),outline='#eda574',width=1)
            paper=paper.rotate(-8+5*e,Image.Resampling.BICUBIC,expand=True)
            im.paste(paper,(int(w*.5-paper.width/2),int(h*.50-paper.height/2+14*(1-e))),paper)
        elif self.scene=='疾风':
            for j in range(42):
                x=int((j*83+t*t*w*(1+j%4))%(w+520))-260
                y=h*(.34+(j*37%35)/100)
                g.polygon([(x-180,y+32),(x+135,y-34),(x+5,y-14)],self.light if j%5 else '#ed5434')
        elif self.scene=='流星':
            for j in range(5):
                x,y=w*(.9-.53*t+j*.13),h*(.10+t*.48-j*.05)
                g.line((x+96,y-56,x,y),self.light,2)
                g.ellipse((x-3,y-3,x+3,y+3),'#fffae3')
        else:
            for j in range(7):
                x=w*(.36+t*.19)+j*27
                y=h*.355+sin(j*1.3+t*2)*19
                a=sin(t*18+j*.5)*6
                g.line((x-10,y+a,x,y,x+10,y+a),self.dark,2)
        if self.scene in ('灯火','信笺','题字','山河','孤舟'):
            for j in range(27):
                p=(t*.45+j*.127)%1
                x=self.sun+sin(j*173.2)*w*(.04+p*.15)
                y=h*(.63+p*.19)
                r=1+6*sin(p*3.14159)**2
                g.line((x-r,y,x+r,y),self.light,width=1)
        if self.scene=='灯火':
            for j in range(4):
                x=(.15+.09*j+.32*t)*w
                y=(.23+.065*j)*h-11*sin(t*3+j)
                g.ellipse((x-4,y-4,x+4,y+6),self.light)
        im.paste(self.type,(0,0),self.type)
        return im
