"""A pinned, articulated moth in a layered morning landscape. No remote assets."""
from math import sin, cos, pi
from functools import lru_cache
import random
import numpy as np
from PIL import Image, ImageDraw, ImageOps
from . import field_scene as field, film_art as art

ACTOR = 'character.moth@1'
STYLE = 'meadow@1'
LOOKS = {'amber@1':'琥珀', 'jade@1':'青玉'}
POSES = {'hover':'悬停', 'glide':'滑翔', 'rise':'上升', 'cover':'部分遮挡', 'off':'离场'}
PALETTE = ['#a4dbd9','#fff2c9','#78b1a3','#397b76','#123c44','#0a2531']


@lru_cache(1)
def landscape():
    sky = Image.new('RGB',(720,1280))
    d = ImageDraw.Draw(sky)
    for y in range(650):
        d.line((0,y,719,y),art.mix((154,214,216),(255,233,182),min(1,y/475)))
    d.ellipse((376,98,632,354),'#fff7d8')
    for x,y,r in [(104,180,81),(576,225,62),(78,238,36)]:
        for a,b in [(-.7,.32),(0,.55),(.6,.4)]:
            z=x+a*r
            d.pieslice((z-b*r,y-b*r,z+b*r,y+b*r),180,360,'#fff4d9')
    for i,(y,shade) in enumerate([(422,'#e9c29c'),(465,PALETTE[2]),(525,PALETTE[3]),(610,PALETTE[4])]):
        pts = [(x,y+42*sin(x*.008+i*3)+12*sin(x*.024+i)) for x in range(0,725,4)]
        d.polygon(pts+[(720,1280),(0,1280)],shade)
    for y in range(660,1280):
        d.line((0,y,719,y),art.mix((18,60,68),(10,37,49),min(1,(y-660)/310)))
    rng = random.Random(43)
    for edge,sgn in [(0,1),(720,-1)]:
        for j in range(11):
            x = edge+sgn*rng.randrange(2,152)
            y = rng.randrange(405,628)
            stem = [(x+sgn*(.35*t+15*sin(t*.018)),y+t) for t in range(0,670-y,5)]
            d.line(stem,PALETTE[4],3)
            for a,b in stem[3::6]:
                k = rng.choice([1,-1])
                d.polygon([(a,b),(a+k*9,b-21),(a+k*37,b-38),(a+k*20,b-10)],PALETTE[4])
            for a in range(5):
                u,v = x+11*cos(a*2*pi/5),y+11*sin(a*2*pi/5)
                d.ellipse((u-7,v-7,u+7,v+7),'#ffd980' if j%2 else '#fff3ca')
            d.ellipse((x-5,y-5,x+5,y+5),'#c97640')
    grain = np.random.default_rng(46).normal(0,2.3,(1280,720,1))
    return Image.fromarray(np.clip(np.asarray(sky)+grain,0,255).astype('uint8'))


class Flight(field.Scene):
    def __init__(self,topic,s,asset,count):
        self.n = s['seconds']*30
        self.ref = s['cast']
        self.pose = self.ref['pose']
        self.bg = landscape().copy()
        art.spaced(self.bg,58,'MEADOW    /    '+s['id'][1:]+'   OF   '+str(count).zfill(2),16,'#164754',4)
        art.label(self.bg,360,726,topic,field.fit(topic,104,606))
        title = s['direction'].split('|',1)[1]
        art.label(self.bg,360,829,title,field.fit(title,44,576),'#ffd785')
        ImageDraw.Draw(self.bg).line((82,904,638,904),'#54817e',2)
        self.guide = None
        if self.ref['actor']!='character.moth@1':
            from .guide import Guide
            self.guide = Guide(asset)
            return
        self.frames = []
        with Image.open(asset) as atlas:
            for k in range(20):
                x,y = 570*(k%5),340*(k//5)
                sprite = atlas.crop((x,y,x+570,y+340)).convert('RGBA')
                if self.ref['look']=='jade@1':
                    rgb = ImageOps.colorize(sprite.convert('L'),'#132735','#dafbd8',mid='#168984')
                    rgb.putalpha(sprite.getchannel('A'))
                    sprite = rgb
                self.frames.append(sprite)
        self.widths = [img.getbbox()[2]-img.getbbox()[0] for img in self.frames]

    def frame(self,n,*,omit=False):
        u = n/(self.n-1)
        a = 2*pi*u
        # Return to a shared screen anchor and wing phase at every cut.
        x,y,tilt = 360+22*sin(a),311-14*sin(2*a),6*sin(a)
        if self.pose=='glide':
            x,y,tilt = 360+130*sin(a)+43*(1-cos(a)),311-27*sin(a)**2,-17*sin(a)-4*(1-cos(a))
        elif self.pose=='rise':
            y -= 53*(1-cos(a))
            x += 28*sin(2*a)
        im = self.bg.copy()
        d = ImageDraw.Draw(im,'RGBA')
        for i in range(26):
            xx = (i*79+16*sin(i+a))%720
            yy = 443+76*sin(i*4.5+a)+27*cos(i*.32+2*a)
            d.ellipse((xx,yy,xx+4,yy+4),(255,249,199,175))
        if self.guide and self.pose!='off' and not omit:
            if self.pose=='wave':
                d.ellipse((183,486,292,556),'#af3d3b')
            self.guide.render(im,u,self.ref)
        elif self.pose!='off' and not omit:
            # Interpolate the span, not the pixels, to keep the eyespots sharp.
            f = (u*round(self.n/30*1.18)*20+1.65*sin(a))%20
            k = int(f)
            near = round(f)%20
            span = self.widths[k]*(1-f+k)+self.widths[(k+1)%20]*(f-k)
            size = 353+28*sin(a)**2
            width = round(size*span/self.widths[near])
            sprite = self.frames[near].resize((width,round(size*340/570)),Image.Resampling.LANCZOS)
            sprite = sprite.rotate(tilt,resample=Image.Resampling.BICUBIC,expand=True)
            art.center(im,sprite,x,y)
        if self.pose=='cover':
            # A foreground blade crosses one wing; the thorax stays identifiable.
            z = 162+88*(1-cos(a))
            d.polygon([(25,616),(84,455),(z,228),(z-25,365),(86,560)],'#205850')
            d.line([(49,579),(z-15,278)],'#4f9083',3)
        d.line((82,904,82+556*u,904),'#f6cb7e',3)
        return im
