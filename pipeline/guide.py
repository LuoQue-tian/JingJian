"""Original paper-cut guide, built from independent coat, face and arm layers."""
from math import sin, cos, pi
from pathlib import Path
import tempfile
from PIL import Image, ImageDraw
from . import shelf, voiceflow as wf

ACTOR = 'character.guide@1'
POSES = {'rest':'静立','nod':'点头','wave':'挥手','cover':'部分遮挡','off':'离场'}
LOOKS = {'amber@1':'黄外套','jade@1':'绿外套'}
SIZE = (480,500)
HAIR, INK, SKIN, SHADE = '#302d40','#202538','#ffc79b','#ec916f'


def layer(kind):
    im = Image.new('RGBA',(960,1000))
    d = ImageDraw.Draw(im)
    def oval(x,y,w,h,color):
        d.ellipse(((x-w)*2,(y-h)*2,(x+w)*2,(y+h)*2),fill=color)
    def poly(points,color):
        d.polygon([(2*x,2*y) for x,y in points],fill=color)
    def line(points,color,width):
        d.line([(2*x,2*y) for x,y in points],fill=color,width=width*2,joint='curve')
    if kind in ('amber@1','jade@1'):
        shell,shadow,highlight = (('#f1a334','#cc622f','#ffce64') if kind=='amber@1'
                                  else ('#318887','#155362','#67c2ac'))
        oval(240,426,144,72,shadow)
        oval(240,432,126,63,shell)
        poly([(105,410),(146,347),(201,321),(280,321),(336,344),(376,403),(345,466),(138,463)],shell)
        poly([(95,425),(140,375),(164,486),(118,463)],shadow)
        poly([(337,377),(381,418),(363,463),(320,484)],shadow)
        poly([(209,255),(271,255),(279,348),(246,371),(198,344)],SHADE)
        line([(158,355),(127,383),(110,414)],highlight,7)
        line([(240,365),(240,491)],shadow,5)
        for y in (401,438,474):
            oval(252,y,5,5,INK)
        poly([(157,310),(200,301),(242,339),(287,302),(328,318),(310,358),(243,379),(175,350)],'#a93839')
        poly([(146,316),(188,302),(250,336),(317,302),(327,329),(250,360),(160,337)],'#e6543c')
        poly([(214,340),(199,421),(165,442),(176,373)],'#d23c32')
        line([(174,419),(198,402)],'#ffd773',5)
        oval(297,411,18,18,INK)
        poly([(297,398),(300,408),(310,411),(300,414),(297,424),(294,414),(284,411),(294,408)],'#ffe395')
    elif kind=='hand':
        # Palm pivots at the elbow (87,411).
        line([(86,426),(61,312)],INK,43)
        line([(86,420),(61,312)],'#af3d3b',37)
        line([(75,386),(64,337)],'#df5340',32)
        line([(58,369),(87,362)],'#ffe493',6)
        oval(59,293,26,32,SKIN)
        for x,y,dx,dy in [(39,291,-12,-35),(51,278,-5,-39),(63,279,1,-36),(76,286,5,-31),(76,302,20,-21)]:
            line([(x,y),(x+dx,y+dy)],SKIN,11)
            oval(x+dx,y+dy,5,5,SKIN)
        line([(56,299),(67,294),(75,296)],SHADE,3)
    else:
        oval(302,75,61,60,INK)
        oval(290,60,46,40,HAIR)
        oval(237,181,132,138,INK)
        oval(237,163,130,126,HAIR)
        for x in (125,355):
            oval(x,208,24,29,SKIN)
            oval(x,208,14,18,SHADE)
            oval(x,236,6,9,'#ffe199')
        oval(240,187,112,119,SKIN)
        oval(240,225,98,85,SKIN)
        d.arc((268,210,698,603),18,150,fill=SHADE,width=5)
        poly([(127,205),(114,150),(144,81),(202,52),(279,48),(347,108),(361,202),(324,166),(296,115),
              (286,153),(252,130),(245,154),(209,126),(172,155),(147,158)],HAIR)
        d.arc((266,109,673,380),196,261,fill='#584358',width=12)
        line([(317,110),(341,138)],'#ffd678',7)
        line([(325,99),(349,127)],'#ed7951',6)
        for x in (188,292):
            oval(x,234,23,9,'#f49b7d')
            line([(x-18,171),(x,165),(x+16,168)],HAIR,5)
            if kind=='blink':
                d.arc((2*x-21,395,2*x+21,420),0,180,fill=INK,width=6)
            else:
                oval(x,205,7,12,INK)
                oval(x+2,200,2,3,'white')
            d.ellipse((2*x-78,331,2*x+78,485),outline=INK,width=9)
            d.arc((2*x-66,344,2*x+65,470),205,248,fill='#fff1ca',width=5)
        d.arc((444,392,516,438),180,360,fill=INK,width=9)
        line([(239,212),(234,228),(244,230)],'#d47958',3)
        d.arc((443,470,522,520),9,172,fill='#873838',width=7)
    return im.resize(SIZE,Image.Resampling.LANCZOS)


def install():
    with wf.exclusive(shelf.ROOT),tempfile.TemporaryDirectory(dir=shelf.ROOT) as folder:
        folder = Path(folder)
        sheet = Image.new('RGBA',(SIZE[0]*5,SIZE[1]))
        for i,part in enumerate([*LOOKS,'head','blink','hand']):
            sheet.paste(layer(part),(i*SIZE[0],0))
        path = folder/'guide.png'
        sheet.save(path)
        item = dict(id=ACTOR,kind='character',title='晨野向导',tags=['人物','外套','眼镜','围巾'],
                    file=path.name,source='pipeline/guide.py',scope='internal-preview',
                    sha256=wf.digest(path),size=list(sheet.size),anchor=[240,300],
                    recipe=dict(generator='guide',frames=5,columns=5,cell=list(SIZE)))
        return wf.key(shelf.install(shelf.ROOT,folder,[item])[ACTOR])


class Guide:
    def __init__(self,path):
        with Image.open(path) as sheet:
            self.parts = [sheet.crop((i*480,0,(i+1)*480,500)) for i in range(5)]

    def render(self,im,u,ref):
        a = 2*pi*u
        swing = (1-cos(a))*.5
        nod = swing*(.65+.35*cos(2*a)) if ref['pose']=='nod' else 0
        base = self.parts[list(LOOKS).index(ref['look'])].copy()
        head = self.parts[3 if min(abs(u-.27),abs(u-.78))<.019 else 2]
        head = head.rotate(2*sin(a)+7*nod,resample=Image.Resampling.BICUBIC,center=(240,300))
        base.alpha_composite(head,(0,round(17*nod)))
        if ref['pose']=='wave':
            angle = -10+13*sin(3*a)+7*cos(a)
            arm = self.parts[4].rotate(angle,resample=Image.Resampling.BICUBIC,center=(87,411))
            base.alpha_composite(arm)
        im.paste(base,(120,101+round(3*sin(a))),base)


if __name__=='__main__':
    print(install())
