"""Light desktop controls, scoped to the dialogue workspace."""
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk, ImageFilter

BG='#ffffff'
PANEL='#f6f7fa'
LINE='#e7e8ef'
INK='#222531'
MUTED='#696e80'
MINT='#6255dc'
GOLD='#b44729'
BLACK='#ffffff'
FONT='Microsoft YaHei UI'
SOFT='#eeecff'


def row(parent,color=BG,**pack):
    f=tk.Frame(parent,bg=color)
    f.pack(fill='x',**pack)
    return f


def text(parent,s='',color=INK,size=14,**pack):
    item=tk.Label(parent,text=s,font=(FONT,-size),bg=parent['bg'],fg=color,anchor='w',
                  justify='left',bd=0,highlightthickness=0)
    item.pack(**(pack or {'fill':'x'}))
    return item


def entry(parent,value='',width=12,**pack):
    field=tk.Entry(parent,relief='flat',bd=0,font=(FONT,-14),bg=BG,fg=INK,insertbackground=INK,
                   highlightthickness=1,highlightbackground='#dfe1ea',highlightcolor=MINT,
                   selectbackground='#dcd7ff',selectforeground=INK,width=width)
    field.insert(0,value)
    field.pack(ipady=6,**pack)
    return field


def fill(widget,value):
    if isinstance(widget,tk.Text):
        widget.replace('1.0','end-1c',value)
        widget.mark_set('insert','end-1c')
        widget.see('insert')
    else:
        widget.delete(0,'end')
        widget.insert(0,value)


def glyph(name,color=MUTED,size=20):
    """Original 24-unit line icons. Cache per Tcl interpreter."""
    scale=5
    image=Image.new('RGBA',(24*scale,24*scale))
    d=ImageDraw.Draw(image)
    def points(coords):return tuple(round(v*scale) for v in coords)
    def line(*p,c=color,w=1.7):
        d.line(points(p),fill=c,width=round(scale*w),joint='curve')
    def rect(x,y,r,b,rad=3,fill=None,c=color,w=1.7):
        d.rounded_rectangle(points((x,y,r,b)),rad*scale,fill,outline=c,width=round(w*scale))
    def circle(x,y,r,c=color,fill=None):
        d.ellipse(points((x-r,y-r,x+r,y+r)),fill,outline=c,width=8)
    if name=='brand':
        rect(0,0,24,24,7,MINT,MINT)
        rect(4.5,7,16,17,3,None,BG,1.65)
        line(16,11,20,8,20,16,16,13,c=BG)
        d.polygon(points((9,10,12.8,12,9,14.2)),fill=BG)
    elif name=='sidebar':
        rect(2.5,4,21.5,20)
        line(9,4,9,20)
    elif name=='plus':
        line(5,12,19,12);line(12,5,12,19)
    elif name=='file':
        line(2,18,2,6,4,4,9,4,11,7,20,7,21,9,21,10)
        line(2,19,5,11,22,11,20,19,2,19)
    elif name=='upload':
        line(4,15,4,20,20,20,20,15)
        line(12,16,12,3);line(6,9,12,3,18,9)
    elif name=='gear':
        for y,x in ((5,8),(12,16),(19,9)):
            line(3,y,x-2,y);circle(x,y,2.5);line(x+2,y,21,y)
    elif name=='search':
        circle(10.3,10.3,6.6);line(15,15,21,21)
    elif name=='history':
        rect(3,4,21,19,4)
        line(6,19,6,22,11,19)
        line(7,10,17,10);line(7,14,13,14)
    elif name=='flow':
        for i in (5,12,19):
            circle(5,i,1.55);line(10,i,20,i)
    elif name=='send':
        line(12,19,12,5,w=2.2);line(5,12,12,5,19,12,w=2.2)
    elif name=='clock':
        circle(12,12,9);line(12,6,12,12,16,14)
    elif name=='down':
        line(6,9,12,15,18,9)
    elif name=='bolt':
        d.polygon(points((13,1,4,14,11,14,10,23,21,9,14,9,16,1)),fill=color)
    elif name=='film':
        rect(3,4,21,20)
        line(3,9,21,9);line(8,4,5,9);line(15,4,12,9)
        d.polygon(points((10,11,15,14,10,17)),fill=color)
    elif name=='check':
        line(4,12,10,18,20,6,w=2.4)
    elif name=='close':
        line(6,6,18,18);line(18,6,6,18)
    elif name=='book':
        rect(3,4,21,20,2)
        line(12,4,12,20);line(6,9,9,9);line(15,9,18,9)
    elif name=='globe':
        circle(12,12,9)
        d.ellipse(points((8,3,16,21)),outline=color,width=7)
        line(3,12,21,12)
    else:
        raise ValueError(name)
    return ImageTk.PhotoImage(image.resize((size,size),Image.Resampling.LANCZOS))


def touch(parent,title,action,icon=None,*,bg=None,fg=INK,hover='#edecf5',size=14,pad=9,
          height=6,align='w',bold=False,image=None,span=None):
    bg=bg or parent['bg']
    pic=image or (glyph(icon,fg,size+4) if icon else None)
    b=tk.Button(parent,text=('  ' if pic and title else '')+title,command=action,bg=bg,fg=fg,
                activebackground=hover,activeforeground=fg,cursor='hand2',anchor=align,
                font=(FONT,-size,'bold' if bold else 'normal'),bd=0,relief='flat',overrelief='flat',
                disabledforeground='#999baa',takefocus=True,highlightthickness=0,
                padx=pad,pady=height,compound='left',image=pic)
    b.image=pic
    if bg!=parent['bg'] and (title or pic):
        # A single native button keeps keyboard handling and hit area intact.
        tw,th=span or b.winfo_reqwidth(),b.winfo_reqheight()
        if pic:
            b.configure(text='     '+title)
        def paint(fill):
            w,h=max(tw,b.winfo_width()),max(th,b.winfo_height())
            if not hasattr(b,'tiles'):b.tiles={}
            if (w,h,fill) not in b.tiles:
                base=Image.new('RGBA',(w*3,h*3))
                ImageDraw.Draw(base).rounded_rectangle((0,0,w*3-1,h*3-1),radius=27,fill=fill)
                base=base.resize((w,h),Image.Resampling.LANCZOS)
                if icon:
                    from PIL.ImageTk import getimage
                    x=(w-90)//2 if span else pad
                    base.alpha_composite(getimage(pic),(x,(h-pic.height())//2))
                if len(b.tiles)>5:b.tiles.clear()
                b.tiles[w,h,fill]=ImageTk.PhotoImage(base)
            b.image=b.tiles[w,h,fill]
            b.configure(image=b.image)
        backdrop=parent['bg']
        b.configure(compound='center',bg=backdrop,activebackground=backdrop,padx=0,pady=0,width=tw,height=th,anchor='center')
        paint(bg)
        b.bind('<Enter>',lambda _:paint(hover) if b['state']=='normal' else None)
        b.bind('<Leave>',lambda _:paint(bg))
        b.bind('<Return>',lambda _:b.invoke())
        return b
    b.bind('<Enter>',lambda _:b.configure(bg=hover) if b['state']=='normal' else None)
    b.bind('<Leave>',lambda _:b.configure(bg=bg))
    b.bind('<Return>',lambda _:b.invoke())
    return b


def btn(parent,title,action,main=False):
    b=touch(parent,title,action,bg=MINT if main else '#eff0f6',fg=BG if main else INK,
            hover='#5142c9' if main else '#e3e4ee',pad=10,height=6,bold=main)
    b.pack(side='left',padx=(0,6))
    return b


class Surface(tk.Canvas):
    """Border and shadow follow the native editable region without covering its caret."""
    def __init__(self,parent,inside=BG,edge=LINE,radius=16,pad=10,shadow=False):
        super().__init__(parent,bg=parent['bg'],bd=0,highlightthickness=0,width=1,height=64)
        self.edge,self.inside,self.radius,self.pad,self.shadow=edge,inside,radius,pad,shadow
        self.inner=tk.Frame(self,bg=inside)
        self.content=self.create_window(pad,pad,anchor='nw',window=self.inner)
        self.tile=self.create_image(0,0,anchor='nw')
        self.tag_lower(self.tile)
        self.inner.bind('<Configure>',self.resize)
        self.bind('<Configure>',self.refresh)

    def resize(self,event):
        if int(self['height'])!=event.height+2*self.pad:
            self.configure(height=event.height+2*self.pad)

    def refresh(self,event=None):
        w,h=self.winfo_width(),self.winfo_height()
        if min(w,h)<=2*self.pad:return
        self.itemconfigure(self.content,width=w-2*self.pad)
        key=(w,h,self.edge)
        if getattr(self,'painted',None)==key:return
        self.painted=key
        im=Image.new('RGBA',(w*2,h*2))
        t=12 if self.shadow else 1
        bounds=(t,t,2*w-t-1,2*h-t-1)
        if self.shadow:
            ImageDraw.Draw(im).rounded_rectangle((13,17,2*w-13,2*h-8),2*self.radius,fill=(33,35,70,33))
            im=im.filter(ImageFilter.GaussianBlur(6))
        ImageDraw.Draw(im).rounded_rectangle(bounds,2*self.radius,self.inside,outline=self.edge,width=2)
        self.photo=ImageTk.PhotoImage(im.resize((w,h),Image.Resampling.LANCZOS))
        self.itemconfigure(self.tile,image=self.photo)


class ComposerText(tk.Text):
    def __init__(self,parent):
        super().__init__(parent,wrap='char',undo=True,maxundo=200,autoseparators=True,height=3,
                         width=1,bg=BG,fg=INK,bd=0,relief='flat',insertbackground=MINT,
                         insertwidth=2,highlightthickness=0,font=(FONT,-16),
                         selectbackground='#dedaff',selectforeground=INK,spacing3=4)
        self.bind('<Control-a>',self.select_all)
        self.bind('<Control-A>',self.select_all)
        self.bind('<Control-Shift-Z>',lambda _:self.event_generate('<<Redo>>'))
        menu=tk.Menu(self,tearoff=False,font=(FONT,-14))
        for label,op in [('撤销','Undo'),('重做','Redo'),('剪切','Cut'),('复制','Copy'),('粘贴','Paste'),('全选','SelectAll')]:
            menu.add_command(label=label,command=lambda action=op:self.event_generate('<<'+action+'>>'))
        self.bind('<Button-3>',lambda e:menu.tk_popup(e.x_root,e.y_root))

    def get(self,first='1.0',last='end-1c'):
        return super().get(first,last)

    def select_all(self,event):
        self.tag_add('sel','1.0','end-1c')
        self.mark_set('insert','end-1c')
        return 'break'
