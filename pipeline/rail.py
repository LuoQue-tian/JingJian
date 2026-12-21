"""Render original railway plates into the same RGB frame contract as idea_art."""
from pathlib import Path
import sys
from threading import local
from PIL import Image,ImageDraw,ImageFont
from . import idea,idea_art
from .desk_core import check
from .idea_sound import TOOLS

# Centered text width <= 79%, baseline center 85.3%, 30px bottom allowance.
CAPTION_MARGIN=int(256*min((1-.79)/2,1-.853-30/1080))
SHADER=Path(__file__).with_suffix('.frag')
VERTEX="""#version 330
void main(){
    gl_Position=vec4(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.,0.,1.);
}"""
_worker=local()


def gpu():
    if not hasattr(_worker,'ctx'):
        if str(TOOLS) not in sys.path:
            sys.path.insert(0,str(TOOLS))
        import moderngl
        ctx=moderngl.create_standalone_context(require=330)
        prog=ctx.program(vertex_shader=VERTEX,fragment_shader=SHADER.read_text('utf8'))
        _worker.ctx=ctx,prog,ctx.vertex_array(prog,[])
    return _worker.ctx


def plate(d,i):
    if d['shots'][i]['scene'] in idea.RAIL:
        return Railway(d,i)
    return idea_art.Plate(d,i)


class Railway:
    def __init__(self,d,i):
        self.shot=d['shots'][i]
        self.index=idea.RAIL.index(self.shot['scene'])
        self.w,self.h=size=(1080,1920) if d['ratio']=='竖屏' else (1920,1080)
        self.ctx,self.prog,self.vao=gpu()
        caption=Image.new('RGBA',size)
        draw=ImageDraw.Draw(caption)
        font=ImageFont.truetype('simsun.ttc',48)
        lines=idea_art.split(self.shot['line'].rstrip('。'),font,self.w*.79)
        check(len(lines)<=3,'请缩短字幕')
        for j,line in enumerate(lines):
            draw.text((self.w/2,self.h*.853-(len(lines)-1-j)*61),line,font=font,
                      fill=(254,248,225),anchor='mm',stroke_width=2,stroke_fill=(7,14,19,182))
        self.text=self.ctx.texture(size,4,caption.tobytes())
        self.fbo=self.ctx.simple_framebuffer(size,components=4)

    def pixels(self,u):
        self.fbo.use()
        self.text.use(0)
        self.prog['size'].value=(self.w,self.h)
        self.prog['time'].value=u*self.shot['seconds']
        self.prog['phase'].value=u
        self.prog['shot'].value=self.index
        self.vao.render(vertices=3)
        return self.fbo.read(components=3,alignment=1)

    def frame(self,u):
        return Image.frombytes('RGB',(self.w,self.h),self.pixels(u))

    def close(self):
        self.fbo.release()
        self.text.release()
