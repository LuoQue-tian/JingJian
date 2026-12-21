"""A continuous sunlit botanical illustration. Render directly from scene geometry."""
from math import sin,cos,pi,exp,radians
import random
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
from .nocturne import font,ease,curve
from .film_art import spaced
W,H=1080,1920
GOLD='#ffce78';CREAM='#ffefd1'
def place(d,x,y,r,c):
    d.ellipse((x-r,y-r,x+r,y+r),fill=c)
def sky():
    rng=random.Random(918)
    y,x=np.mgrid[:H,:W].astype('float32')
    rad=((x-790)**2+(y-390)**2)**.5
    glow=np.exp(-(rad/335)**2)
    stops=[0,310,768,1010,1290,1630,1920]
    colors=[(100,188,203),(161,218,218),(255,234,177),(107,175,148),(24,82,78),(12,53,56),(9,39,48)]
    pixels=np.stack([np.interp(y,stops,a) for a in zip(*colors)],axis=-1)
    pixels+=(np.array([255,241,191])-pixels)*glow[:,:,None]
    im=Image.fromarray(pixels.astype('uint8'))
    d=ImageDraw.Draw(im,'RGBA')
    place(d,790,390,124,'#fffad9')
    d.ellipse((652,252,928,528),outline='#fffceb99',width=2)
    for i in range(42):
        a=2*pi*i/42;r=151+rng.random()*20
        d.line((790+145*cos(a),390+145*sin(a),790+r*cos(a),390+r*sin(a)),(255,248,202,110),2)
    for i in range(11):
        px=rng.randrange(-40,1110);py=rng.randrange(230,665)
        for j in range(6):
            xx=px+rng.randint(-130,130);yy=py+rng.randint(-15,15)
            d.ellipse((xx-100,yy-6,xx+125,yy+6),(255,253,224,35))
    for i,(base,h,tint) in enumerate([(693,100,(104,167,167,85)),(792,88,(76,159,146,100)),(874,91,(45,135,125,138)),(965,76,(30,107,106,150)),(1030,79,(21,85,81,218))]):
        pts=[]
        for px in range(-5,1090,3):
            py=base+h*(.64*sin(px/145+2*i)+.25*sin(px/63+i)+.1*sin(px/26))+.9*rng.uniform(-4,4)
            pts.append((px,py))
        d.polygon(pts+[(1090,1340),(-5,1340)],tint)
        if i>=3:
            for px,py in pts:
                h0=rng.uniform(3,52)*(1 if i==4 else .6)
                d.polygon([(px-6,py+6),(px,py-h0),(px+6,py+5)],tint)
    # Fade the landscape into an ink-coloured reading area.
    q=np.asarray(im).astype('float32')
    a=np.clip((y-946)/300,0,1)
    a=a*a*(3-2*a)
    q+=(np.array([13,62,63])+(y[:,:,None]-1250)*np.array([-.008,-.04,-.026])-q)*a[:,:,None]
    q+=np.random.default_rng(74).normal(0,2.3,(H,W,1))
    im=Image.fromarray(q.clip(0,255).astype('uint8'))
    d=ImageDraw.Draw(im)
    for y0,col in [(177,'#478d8a'),(1749,'#48736b')]:
        d.line((94,y0,986,y0),col,2);d.polygon([(530,y0),(540,y0-7),(550,y0),(540,y0+7)],'#fff3c5')
    spaced(im,119,'ROOT STORIES     /     03',23,'#114d52',6)
    spaced(im,1790,'V O C A B U L A R Y',18,'#b6dad0',4)
    return im
def wind(t):
    z=max(0,t-5.12)
    return (ease((t-.32)/2.3)*(.89+.11*ease((t-3)/1.4))*(1+.027*sin(5.1*t))*
        exp(-2.22*z)*(cos(4.88*z)+.455*sin(4.88*z))+.024*sin(t*2.1))
def knot(u,t):
    p=wind(t)
    return (-36+939*u-51*p*u**2,915-690*u+265*u**2+234*p*u**2+12*sin(9*u))
def foliage(d,t):
    bend=wind(t)
    pts=[knot(i/92,t) for i in range(93)]
    def line(f):return [(x,y+f*(42-37*i/92)) for i,(x,y) in enumerate(pts)]
    d.polygon(line(-.50)+line(.50)[::-1],'#69442a')
    d.polygon(line(-.47)+line(-.22)[::-1],'#bb803e')
    d.line(line(-.48),'#e9ad61',2)
    for j,u in enumerate([.05,.14,.21,.30,.38,.435,.54,.62,.705,.78,.875,.94,1]):
        x,y=knot(u,t)
        direction=-1.9 if j%2==0 else .85
        a=direction+.59*bend+.05*sin(t*3+j)+.27*sin(j*5)
        length=(1.06-u*.64)*(164+32*sin(j*8))
        if j==1:length*=.76
        dx,dy=length*cos(a),length*sin(a)
        d.line((x,y,x+dx,y+dy),'#7e5c32',max(3,7-j//3))
        for k,part in enumerate((.36,.52,.75,.9,1)):
            theta=a+(-1 if k%2==0 else 1)*(.78 if k<4 else .02)+.13*sin(3*t+j+k)+.15*bend
            f=1.2-u*.46;L=(80+13*sin(j+k))*f
            xx,yy=x+dx*part,y+dy*part
            def at(i,b):
                return xx+L*(i*cos(theta)-b*sin(theta)), yy+L*(i*sin(theta)+b*cos(theta))
            line=[at(i/16,.072*sin(pi*i/16)) for i in range(17)]
            for side,col in [(-1,['#387765','#38816f','#13645d','#287860'][j%4]),(1,['#66ab6b','#96c65e','#8fbd60','#70b776'][(j+k)%4])]:
                border=[at(i/16,(.072+side*.203)*sin(pi*i/16)**.86) for i in range(17)]
                d.polygon(line+border[::-1],col)
            d.line(line,'#ccd881',1)
            for i in (.26,.43,.6):d.line([at(i,.05),at(i+.2,.212)],'#afd377',1)
        if j in [2,5,8,10]:
            for k in range(3):
                px=x+dx*.8+13*cos(2.1*k);py=y+.8*dy+13*sin(2.1*k)
                place(d,px,py,10,'#d46534');place(d,px-2,py-3,4,'#ffb358')
# Follow the branch while perched, then fly in world coordinates.
def flight(t):
    anchor=knot(.78,t)
    keys=[(0,0,0),(1.15,0,0),(2.4,-176,-111),(3.58,-396,-191),(4.96,-242,-117),
          (6.45,34,-152),(8.2,-146,-209),(10.9,-295,-109),(13.0,-119,-184),
          (14.3,61,-109),(16.6,-195,-195),(18.1,-349,-52),(19.3,-258,-104),(21.55,0,0),(24,0,0)]
    for i in range(len(keys)-1):
        a,b=keys[i:i+2]
        if t<=b[0]:break
    u=max(0,min(1,(t-a[0])/(b[0]-a[0])))
    def coord(k):
        def tangent(j):
            if j<=1 or j>=len(keys)-2:return 0
            l,r=keys[j-1],keys[j+1]
            return (r[k]-l[k])*(b[0]-a[0])/(r[0]-l[0])
        return a[k]+(b[k]-a[k])*u*u*(3-2*u)+tangent(i)*u*(1-u)**2-tangent(i+1)*u*u*(1-u)
    air=ease((t-1.15)/.65)*(1-ease((t-20.65)/.9))
    fixed=knot(.78,0)
    anchor=tuple(a+(b-a)*air for a,b in zip(anchor,fixed))
    return anchor[0]+coord(1)+8*sin(t*7)*air,anchor[1]+coord(2)-37+10*sin(t*8.8)*air,air
def butterfly(im,t):
    x,y,air=flight(t)
    vx=flight(t+.02)[0]-flight(t-.02)[0]
    angle=.42*vx/(8+abs(vx))-.15+.14*sin(t*3)
    # Project two hinged pairs of wings, with slower incomplete beats on the perch.
    phase=2*pi*(1.12*t+2.65*(max(0,t-1.1)-max(0,t-21.45))+.09*sin(4*t))
    a=(1-air)*(.8+.26*cos(phase))+air*(.65+.56*cos(phase))
    icon=Image.new('RGBA',(620,620))
    d=ImageDraw.Draw(icon)
    def proj(dx,dy):
        return (310+2*(dx*cos(angle)-dy*sin(angle)),310+2*(dy*cos(angle)+dx*sin(angle)))
    for side in (-1,1):
        for k in (1,0):
            beta=a+(.12*sin(phase-.7) if k else 0)+side*.09*sin(t*3)
            def p(u,v):
                return proj(side*u*cos(beta),v-u*.19*sin(beta))
            if k:
                boundary=curve((1,3),(118,-50),(90,110),(37,67),28)+curve((37,67),(13,63),(7,35),(1,3),16)
            else:
                boundary=curve((1,7),(12,-56),(99,-101),(111,-73),24)+curve((111,-73),(114,6),(70,23),(1,7),26)
            d.polygon([p(*z) for z in boundary],'#202d32')
            cy=27 if k else -22
            d.polygon([p(36+(u-36)*.8,cy+(v-cy)*.8) for u,v in boundary],'#ee6924' if k else '#ff922d')
            for j in range(4,len(boundary)-2,6):
                u,v=boundary[j]
                d.line([p(3,0),p(30,cy*.8),p(u,v)],'#5a331f',4)
                ox,oy=p(36+(u-36)*.9,cy+(v-cy)*.89)
                place(d,ox,oy,4,'#fff1c6')
            if not k:
                for u,v in [(73,-51),(85,-36),(67,-28)]:
                    ox,oy=p(u,v);place(d,ox,oy,11,'#312932');place(d,ox,oy,6,'#ffdf78')
    d.line([proj(0,-24),proj(0,36)],'#1d3232',17)
    place(d,*proj(0,-25),13,'#132b2e')
    for side in (-1,1):
        d.line([proj(0,-24),proj(10*side,-46),proj(17*side,-51)],'#163238',3)
    icon=icon.resize((310,310),Image.Resampling.LANCZOS)
    im.paste(icon,(round(x)-155,round(y)-155),icon)
class Spring:
    def __init__(self):
        self.bg=sky()
    def frame(self,n):
        t=n/30
        im=self.bg.copy()
        d=ImageDraw.Draw(im,'RGBA')
        for j in range(25):
            x=(j*237+t*(25+j%4*9)+215*ease((t-.8)/4))%1330-120
            y=300+(j*173)%625+11*sin(t*2+j)
            if t<5.9:
                c=int(max(0,wind(t))*142)
                d.line(curve((x,y),(x+60,y+20),(x+95,y-3),(x+190,y+5)),fill=(255,255,236,c),width=2)
            place(d,x,y,2+j%3,(255,247,193,145))
        foliage(d,t)
        butterfly(im,t)
        stages=[(0,5,'Bend or break?','A branch in the wind'),(5,11,'resilient','spring back'),
                (11,18,'re  +  salire','back     /     jump'),(18,24,'resilient','to recover after a setback')]
        for i,(lo,hi,word,gloss) in enumerate(stages):
            if not lo<=t<hi:continue
            strength=ease((t-lo)/.38)*ease((hi-t)/.32)
            ink=ImageDraw.Draw(im,'RGBA')
            size=[104,150,122,150][i]
            y=1190+16*(1-strength)
            face=font(size)
            x=(1080-face.getlength(word))/2
            for j,ch in enumerate(word):
                delay=j*.045 if i in (1,3) else 0
                k=ease((t-lo-delay)/.41)
                delta=0 if i not in (1,3) else 36*exp(-4*max(0,t-lo-delay))*sin(10*max(0,t-lo-delay))
                color=(255,206,120) if i==2 and j<2 else (255,239,207)
                ink.text((x+face.getlength(word[:j]),y+delta),ch,font=face,anchor='ls',fill=(*color,int(255*strength*k)))
            ink.text((540,1292),gloss,font=font(49),anchor='mm',fill=(255,203,121,int(strength*255)))
        for i,(lo,hi,_,_) in enumerate(stages):
            x=116+i*218
            d.line((x,1390,x+193,1390),'#427672',3)
            if t>=lo:d.line((x,1390,x+193*min(1,(t-lo)/(hi-lo)),1390),GOLD,4)
        return im
