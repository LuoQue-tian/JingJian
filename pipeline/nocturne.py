"""Nocturne. Original vector-like moth, illuminated lettering and frosted panes."""
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops, ImageOps
from functools import lru_cache
import numpy as np, math, random
from math import cos,sin,pi
W,H=720,1280
ink='#091a27'; gold='#f8c684'; paper='#fff1cd'; jade='#98d7cb'
FILES=['georgiai.ttf','georgia.ttf','georgiaz.ttf','msyh.ttc','arial.ttf']
@lru_cache(None)
def font(n,k=0):return ImageFont.truetype('C:/Windows/Fonts/'+FILES[k],n)
def text(im,x,y,txt,n,fill=paper,k=0,anchor='mm'):
    ImageDraw.Draw(im).text((x,y),txt,font=font(n,k),anchor=anchor,fill=fill)
def line(im,points,fill=gold,w=1):
    ImageDraw.Draw(im).line(points,fill,width=w,joint='curve')
def ease(u):
    u=max(0,min(1,u));return u*u*u*(10+u*(-15+u*6))
def curve(a,b,c,d,n=28):
    return [tuple(round((1-t)**3*i+3*t*(1-t)**2*j+3*t*t*(1-t)*k+t**3*l) for i,j,k,l in zip(a,b,c,d)) for t in np.linspace(0,1,n)]
def ellipse(d,x,y,r,col,w=0):
    d.ellipse((x-r,y-r,x+r,y+r),outline=col,width=w) if w else d.ellipse((x-r,y-r,x+r,y+r),fill=col)
@lru_cache(None)
def background():
    rng=random.Random(108)
    y,x=np.mgrid[:H,:W].astype('float32')
    dist=np.hypot((x-360)*1.05,y-588)
    a=np.exp(-dist**2/180000)
    noise=np.random.default_rng(812).normal(0,1.95,(H,W))
    def rgb(cols,amp):
        return Image.fromarray(np.clip(np.stack([u+a*v+noise*amp for u,v in cols],-1),0,255).astype('uint8'))
    bg=rgb([(5,14),(15,58),(26,66)],1)
    d=ImageDraw.Draw(bg)
    for i in range(210):
        x0=rng.randrange(20,700);y0=rng.randrange(117,963)
        ellipse(d,x0,y0,rng.choice([0.6,1,1.2]),rng.choice(['#467075','#25464b','#9b8860']))
    # Engraved botanical corners
    for side in [-1,1]:
        for i in range(7):
            x0=360+side*rng.randrange(316,398)
            top=rng.randrange(590,905)
            def pos(t):return x0-side*(62*t*t+15*sin(i+t*5)),985+(top-985)*t
            col=['#163d42','#24505a','#3c6461','#112f39'][i%4]
            d.line([pos(j/32) for j in range(33)],col,2)
            for j in range(2,10):
                x1,y1=pos(j*.1)
                dx=side*(-1)**j*rng.randrange(14,46)
                dy=-rng.randrange(28,70)
                tip=(x1+dx,y1+dy)
                d.polygon(curve((x1,y1),(x1+dx,y1-11),(tip[0],tip[1]+12),tip)+
                          curve(tip,(x1+dx*.5,y1+dy*.35),(x1,y1-19),(x1,y1)),col)
    for r,c in [(311,'#436767'),(299,'#977b52'),(294,'#243e42')]:
        d.arc((360-r,619-r,360+r,619+r),209,331,c,1)
        d.arc((360-r,619-r,360+r,619+r),28,152,c,1)
    for i in range(120):
        a0=i*pi/60
        if abs(sin(a0))<.51:continue
        q=6 if i%5 else 13
        d.line([(360+r*cos(a0),619+r*sin(a0)) for r in [301,301+q]],'#947b57')
    for side in [-1,1]:
        line(bg,[(360+side*20,68),(360+side*311,68)],'#917352')
    d.polygon([(360,59),(364,65),(372,68),(364,71),(360,77),(356,71),(348,68),(356,65)],gold)
    text(bg,51,47,'R O O T   S T O R I E S',13,gold,4,'lm')
    text(bg,668,47,'N O C T U R N E     /     0 2',12,jade,4,'rm')
    return bg
@lru_cache(None)
def moon():
    n=510
    y,x=np.mgrid[:n,:n]
    r=np.hypot(x-255,y-255)
    g=np.random.default_rng(48)
    noise=g.normal(0,4,r.shape)
    for k in [7,22,64]:
        noise+=np.asarray(Image.fromarray(g.normal(0,2,(k,k)).astype('float32')).resize((n,n),Image.Resampling.BICUBIC))
    v=np.clip(.72*y/n+.28*x/n,0,1)
    pix=np.stack([248-77*v+noise,239-35*v+noise,183+18*v+noise,np.clip(254*(254-r),0,255)],-1)
    return Image.fromarray(np.clip(pix,0,255).astype('uint8'))
@lru_cache(None)
def wing():
    im=Image.new('RGBA',(280,292))
    d=ImageDraw.Draw(im)
    def draw(points,c,stroke,w=3):
        d.polygon(points,c);d.line(points+[points[0]],stroke,w,joint='curve')
    base=(15,124)
    tail=curve(base,(93,95),(224,151),(180,210))+curve((180,210),(151,242),(69,199),(100,281))+curve((100,281),(50,267),(29,172),base)
    draw(tail,'#f1b352','#251e2b',6)
    for j in range(8):
        end=tail[16+j*5]
        d.line(curve(base,(56,150),(end[0]-10,end[1]-17),end),'#8f352c',3)
    top=curve(base,(66,38),(177,24),(264,10))+curve((264,10),(229,55),(246,135),(185,163))+curve((185,163),(137,179),(55,116),base)
    draw(top,'#2b202b','#1d1a22',6)
    cells=[(257,15),(227,61),(214,98),(199,129),(167,148),(129,142),(81,128)]
    for i,(b,c) in enumerate(zip(cells,cells[1:])):
        a=(24+i*3,119-i*2)
        col=['#ffce6a','#ed9546','#e37037','#d8542d','#e47236','#ffb745'][i]
        draw(curve(a,(88,63+i*13),(b[0]-50,b[1]+6),b)+curve(b,(b[0]-9,b[1]+3),(c[0]+6,c[1]-4),c)+curve(c,(c[0]-33,c[1]-12),(99,68+i*13),a),col,'#522628',2)
    for i in range(16):
        x,y=top[29+int(i*1.65)]
        ellipse(d,x-6,y-4,2+(i%3),paper)
    for x,y,r in [(138,87,22),(118,178,18)]:
        for k,c in [(1.15,'#fada7b'),(.97,'#76232c'),(.78,'#1d2430'),(.48,'#60b0a4'),(.34,'#102330')]:
            ellipse(d,x,y,r*k,c)
        ellipse(d,x-3,y-4,3,paper)
    for j in range(6):
        d.line(curve(base,(61,69),(134,46-j),(242,18+j)),'#f7b967',1)
    return im
def moth(im,x,y,w,t,tilt):
    # Wings fold around the thorax. Two bright eyespots survive a shallow fold.
    sprite=Image.new('RGBA',(570,340))
    phase=2*pi*t*1.18+.4*sin(2*t)
    spread=.40+.59*(.5+.5*cos(phase))**.78
    half=wing().resize((int(279*spread),int(258+22*spread)),Image.Resampling.BICUBIC)
    for side in [-1,1]:
        h=half if side>0 else ImageOps.mirror(half)
        sprite.alpha_composite(h,(280 if side>0 else 290-h.width,20+int(19*(1-spread))))
    d=ImageDraw.Draw(sprite)
    for side in [-1,1]:
        d.line(curve((285,119),(285+11*side,60),(285+71*side,61),(285+60*side,39)),'#2e2130',3)
        ellipse(d,285+side*60,39,3,ink)
    d.ellipse((273,118,297,222),'#281d26')
    for yy in range(143,214,9):d.line((279,yy,291,yy),'#c17642',3)
    d.ellipse((269,106,301,161),'#432331',outline='#f7a241',width=3)
    ellipse(d,285,107,10,'#261e28')
    sprite=sprite.rotate(tilt,Image.Resampling.BICUBIC,expand=True)
    sc=w/570
    sprite=sprite.resize((round(sprite.width*sc),round(sprite.height*sc)),Image.Resampling.LANCZOS)
    im.paste(sprite,(int(x-sprite.width/2),int(y-sprite.height/2)),sprite)

@lru_cache(None)
def frost():
    layer=Image.new('RGB',(566,566),'#b7ddd7')
    d=ImageDraw.Draw(layer)
    r=random.Random(145)
    for x in range(0,566,5):
        d.line((x,0,x,565),r.choice(['#87b5b7','#d5f3dd','#b2dddb']),1)
    for _ in range(9000):
        d.point((r.randrange(566),r.randrange(566)),r.choice([paper,'#679595']))
    return layer

def pane(im,x,r,y=619):
    x0,y0=360-r,y-r
    crop=im.crop((x0,y0,x0+r*2,y0+r*2))
    blur=crop.filter(ImageFilter.GaussianBlur(max(8,int(.086*r))))
    blur=Image.blend(blur,frost().crop((0,0,2*r,2*r)),.25)
    mask=Image.new('L',crop.size)
    ellipse(ImageDraw.Draw(mask),r,r,r-1,255)
    edge=int(x-x0)
    if edge>0:ImageDraw.Draw(mask).rectangle((0,0,edge,2*r),0)
    im.paste(blur,(x0,y0),mask)
    if 0<edge<2*r:
        h=math.sqrt(max(0,r*r-(r-edge)**2))
        line(im,[(x,y-h),(x,y+h)],paper,3)

def frame(scene,n,count,fps):
    u=min(1,n/max(1,count-1))
    t=n/fps
    mode=scene['mode']
    im=background().copy()
    d=ImageDraw.Draw(im)
    def orb(x,y,r):
        b=moon() if r==255 else moon().resize((2*r,2*r),Image.Resampling.LANCZOS)
        im.paste(b,(x-r,y-r),b)
        ellipse(d,x,y,r+6,'#c4ac71',1)
    def label(x,y,s,c=jade):text(im,x,y,s,17,c,4)
    title=scene['title']
    if mode=='pair':
        text(im,360,211,title,54)
        for x in (202,518):
            orb(x,608,144)
            moth(im,x,606+13*sin(3*t),258,t*.62,8*sin(1.5*t))
            if x==518:
                crop=im.crop((374,464,662,752))
                fog=Image.blend(crop.filter(ImageFilter.GaussianBlur(15)),frost().crop((0,0,288,288)),.28)
                mask=Image.new('L',(288,288));ellipse(ImageDraw.Draw(mask),144,144,143,255)
                im.paste(fog,(374,464),mask)
            text(im,x,810,'A' if x<360 else 'B',38,gold,0)
        label(360,865,'C H O O S E   A   P A N E')
    elif mode=='roots':
        # Light sweeps through a cut-out word. Only the morpheme being spoken lights up.
        orb(360,619,250)
        moth(im,352,589,430,t*.34,8*sin(t))
        pane(im,102,251)
        shade=Image.new('RGBA',im.size)
        q=ImageDraw.Draw(shade)
        q.rounded_rectangle((31,489,689,736),radius=22,fill=(8,28,39,241),outline=gold,width=2)
        im.paste(shade,(0,0),shade)
        label(360,220,'T H E   A N A T O M Y   O F   A   W O R D')
        v=ease((t-2.43)/.66)
        for i,(x,s,sub) in enumerate([(179,'trans','across'),(394,'luc','light'),(560,'ent','')]):
            text(im,x,589,s,78,gold if i==int(v>.45) else paper,2)
            if sub and (i==0 or v>.3):text(im,x,675,sub,33,jade)
        for x in (311,478):line(im,[(x,539),(x,697)],'#596656')
        x=100+475*ease((u-.06)/.81)
        d.line((100,762,x,762),gold,2)
        d.polygon([(x,756),(x+9,762),(x,768),(x-9,762)],paper)
    else:
        orb(360,619,255)
        if mode in ('moon','veil'):
            clock=t+scene.get('phase',0)
            xx=360-63*(1-ease(clock/2.1))+29*sin(clock*1.3)
            yy=611+32*cos(clock*2.1)-56*sin(clock*.84)
            moth(im,xx,yy,370+34*cos(clock*1.4),clock*.82,-14*cos(clock*1.3))
            if mode=='moon':
                text(im,360,203,title,70)
                label(360,275,'B E H I N D   T H E   G L A S S')
                if u>.62:pane(im,626-112*ease((u-.62)/.38),256)
            else:
                pane(im,514-431*ease(u/.72),256)
                text(im,360,203,title,70)
                label(360,275,'F R O S T E D')
        else:
            moth(im,360+22*sin(t*2),590+29*cos(t*1.2),386,t*.34,7*sin(t))
            pane(im,95,256)
            text(im,360,197,'Soft focus' if mode=='word' else 'B  ·  Frosted glass',62)
            if mode=='word':label(360,266,'A D J E C T I V E')
            else:label(360,266,'T H E   A N S W E R')
            # Split a single word across clear and frosted regions.
            txt=Image.new('RGBA',(W,177))
            text(txt,360,85,title,72,ink,2)
            v=ease((u-.01)/.53)
            edge=int(721*v)
            soft=txt.filter(ImageFilter.GaussianBlur(9))
            soft.paste(txt.crop((0,0,edge,177)),(0,0))
            im.paste(soft,(0,546),soft)
    for i in range(23):
        xx=360+int(284*cos(i*3.87+t*.06))
        yy=620+int(273*sin(i*3.87+t*.06))
        r=1.1+sin(t*2+i*7)
        if r>1.1:ellipse(d,xx,yy,r,gold)
    line(im,[(48,966),(672,966)],'#456063')
    return im

