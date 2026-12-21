"""Four one-variable studies. The two scenes load verified assets, not copies of drawing code."""
from functools import lru_cache
from math import sin, cos, pi
from PIL import Image, ImageDraw, ImageFilter, ImageOps
import numpy as np
from . import nocturne as a

STUDIES=[
 ('sweep','veil','curve','linear','smooth','透光与轮廓','玻璃经过时，哪一版更容易看清翅膀怎样消失？'),
 ('placement','veil','dy',0,-57,'主体位置','哪一版更容易让视线先落到飞蛾上，再读到字幕？'),
 ('palette','veil','tint','amber','blue','颜色与辨认','哪一版更容易分辨翅膀上的眼斑？'),
 ('lens','inspect','curve','linear','smooth','追踪线索','哪一版更容易跟随放大镜找到松脱的金线？')]
DEFAULT={'curve':'smooth','dy':0,'tint':'amber'}
KEYS={'veil':['scene.night@1','prop.moon@1','texture.frost@1','character.moth@1','sfx.glass@1'],
      'inspect':['scene.night@1','character.moth@1','prop.scarf@1','sfx.glow@1']}
START={'veil':156,'inspect':1314}
COUNT={'veil':168,'inspect':204}
def position(n,mode,curve):
    start,stop=(12,110) if mode=='veil' else (13,122)
    t=min(1,max(0,(n-start)/(stop-start)))
    return a.ease(t) if curve=='smooth' else t

def paste(im,layer,x,y):
    im.paste(layer,(round(x-layer.width/2),round(y-layer.height/2)),layer)
def captions(im,en,zh):
    a.text(im,360,1058,en,38,a.paper)
    a.text(im,360,1134,zh,24,'#bcceca',3)

class Scene:
    def __init__(self,mode,paths,catalog):
        self.mode=mode
        self.catalog=catalog
        self.pics={}
        for k,p in paths.items():
            if p.suffix=='.png':
                with Image.open(p) as im:self.pics[k]=im.copy()
        self.back=self.pics['scene.night@1'].copy()
        if mode=='veil':
            paste(self.back,self.pics['prop.moon@1'],360,619)
            a.ellipse(ImageDraw.Draw(self.back),360,619,261,'#c4ac71',1)
            a.text(self.back,360,199,'Translucent',67)
            a.text(self.back,360,272,'F R O S T E D    G L A S S',17,a.jade,4)
            self.mask=Image.new('L',(512,512))
            a.ellipse(ImageDraw.Draw(self.mask),256,256,255,255)
            self.frost=self.pics['texture.frost@1'].crop((0,0,512,512))
        else:
            a.text(self.back,360,199,'Inspect',74)
            a.text(self.back,360,272,'T H E    L O O S E    T H R E A D',16,a.jade,4)
            self.weave()
    @lru_cache(64)
    def cell(self,key,n,tint='amber'):
        spec=self.catalog[key]['recipe']
        w,h=spec['cell']
        y,x=divmod(n%spec['frames'],spec['columns'])
        c=self.pics[key].crop((x*w,y*h,x*w+w,y*h+h))
        if tint=='blue':
            v=np.asarray(c.convert('RGB').convert('HSV')).copy()
            # Rotate hue only. Alpha, value, saturation and wing texture stay fixed.
            v[:,:,0]=(v[:,:,0].astype('uint16')+129)%256
            c2=Image.frombytes('HSV',c.size,v.tobytes()).convert('RGB')
            c2.putalpha(c.getchannel('A'))
            return c2
        return c
    def weave(self):
        rng=np.random.default_rng(524)
        y,x=np.mgrid[:494,:556]
        z=6*np.sin(x*1.6)+5*np.sin(y*1.9)+4*rng.normal(size=x.shape)+14*np.cos(x*.024)
        wool=Image.fromarray(np.clip(np.stack([132+z,38+z*.61,48+z*.52],-1),0,255).astype('uint8'))
        d=ImageDraw.Draw(wool)
        for i in range(7):
            for j in range(6):
                px=88*i+44*(j%2);py=74*j+41
                for m in [17,25]:
                    d.polygon([(px-m,py),(px,py-m),(px+m,py),(px,py+m)],outline='#b95447',width=1)
                a.ellipse(d,px,py,3,'#d38158')
        # The same moth now appears as a woven insignia in the cloth.
        patch=self.cell('character.moth@1',0).resize((220,131),Image.Resampling.LANCZOS)
        paste(wool,patch,275,195)
        for y0 in [28,33,390,395,420,426]:
            d.line((0,y0,555,y0),'#e6b56a',2)
        d.rectangle((0,433,555,493),fill='#122737')
        for j in range(45):
            px=j*13
            d.line((px,432,px+3,448,px-1,477+int(sin(j)*10)),'#f18253',3)
            d.line((px+4,432,px+6,452,px+3,482+int(sin(j)*10)),'#d85641',2)
        thread=a.curve((316,406),(394,404),(442,403),(443,366))+a.curve((443,366),(441,314),(393,369),(450,390))+a.curve((450,390),(498,404),(521,440),(505,473))
        d.line([(x+2,y+3) for x,y in thread],'#552121',5)
        d.line(thread,'#ffcd60',4)
        d.line(thread,'#fff3be',1)
        mask=Image.new('L',wool.size)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,555,493),radius=31,fill=255)
        self.back.paste(wool,(82,375),mask)
        ImageDraw.Draw(self.back).rounded_rectangle((81,374,638,869),radius=31,outline='#c49455',width=2)
        a.text(self.back,149,334,'Nº  01     /     WOOL',14,a.gold,4,'lm')
        paste(self.back,self.cell('prop.scarf@1',33).resize((75,68),Image.Resampling.LANCZOS),108,330)
        self.lensmask=Image.new('L',(212,212))
        a.ellipse(ImageDraw.Draw(self.lensmask),106,106,104,255)
    def draw(self,n,settings):
        u=position(n,self.mode,settings['curve'])
        im=self.back.copy()
        d=ImageDraw.Draw(im)
        if self.mode=='veil':
            t=n/30
            sprite=self.cell('character.moth@1',round(t*20*.86),settings['tint'])
            sprite=sprite.resize((371,221),Image.Resampling.LANCZOS).rotate(8*sin(t*1.43),Image.Resampling.BICUBIC,expand=True)
            paste(im,sprite,360+29*sin(t*1.5),619+13*cos(t*2.12)+settings['dy'])
            edge=round(512*(1-u))
            box=(104,363,616,875)
            crop=im.crop(box).filter(ImageFilter.GaussianBlur(22))
            glass=Image.blend(crop,self.frost,.25)
            m=self.mask.copy()
            if edge:ImageDraw.Draw(m).rectangle((0,0,edge-1,511),0)
            im.paste(glass,(104,363),m)
            if 0<edge<512:
                h=(256**2-(edge-256)**2)**.5
                d.line((104+edge,619-h,104+edge,619+h),a.paper,3)
            if 3<=n<59:captions(im,'Light still gets through.','光依然能透过来。')
            if 78<=n<137:captions(im,'But the details disappear.','但细节看不清了。')
        else:
            x,y=round(193+327*u),round(554+197*u-36*sin(pi*u))
            crop=self.back.crop((x-57,y-57,x+57,y+57)).resize((212,212),Image.Resampling.BICUBIC)
            for size,color in [(27,'#162333'),(19,'#c68444'),(12,'#633a29')]:
                d.line((x-64,y+66,x-171,y+172),color,size)
            im.paste(crop,(x-106,y-106),self.lensmask)
            for r,col,w in [(115,'#111b28',6),(110,'#c28b50',8),(103,'#ffe4a5',3),(99,'#472f25',2)]:
                a.ellipse(d,x,y,r,col,w)
            d.arc((x-91,y-91,x+91,y+91),192,267,'#fff3ce',4)
            if 7<=n<75:captions(im,'To inspect is to look closely.','inspect 就是仔细查看。')
            if 116<=n<188:captions(im,'There it is, right by the fringe.','找到了，就在流苏旁。')
        a.line(im,[(48,966),(672,966)],'#456063')
        return im

