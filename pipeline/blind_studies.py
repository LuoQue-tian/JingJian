"""Build eight synchronized, single-variable internal comparisons from F2."""
import subprocess,hashlib,tempfile,os,shutil
from pathlib import Path
import numpy as np
from PIL import Image,ImageChops,ImageOps
from . import roles as r,film_art as art,voiceflow as wf,picture as pic,executor as ex
from .executor import check
WORK=r.ROOT/'studies'
ART='708737ca1be64fff083474d3b08a39bf1c59ac833e615a5f4e60efa2bd198a9f'
BASE='d986815c978f50d9b324af9aa423ac36aeac89405580ff2e30defda2f308cffc'
PARAMS={'composition':['原位','主体上移 50 像素'],'palette':['暖白字','薄荷色字'],
        'motion':['原逐字时间','逐字进度五次缓入缓出'],'transition':['原镜间淡变','切点前后各 8 帧叠化']}
class Variant(art.Scene):
    axis=None
    def type(self,im,word,y,progress,t,split=0,delay=0):
        if self.axis=='motion' and progress<.64:
            progress=.64*art.ease(progress/.64)
        if self.axis=='palette':before=im.crop((0,370,720,745))
        super().type(im,word,y,progress,t,split,delay)
        if self.axis=='palette':
            area=im.crop((0,370,720,745))
            mask=ImageChops.difference(before,area).convert('L').point(lambda x:255 if x else 0)
            rgb=np.asarray(area).astype('float32')
            rgb*=np.array([.59,.96,1.],dtype='float32')
            im.paste(Image.fromarray(rgb.astype('uint8')),(0,370),mask)

def input_stream(src,start,count):
    return subprocess.Popen([pic.FF,'-v','error','-ss',str(start/30),'-i',src,'-frames:v',str(count),
        '-vf','scale=720:1280','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE)
def read_frame(proc):
    raw=proc.stdout.read(720*1280*3)
    check(len(raw)==720*1280*3,'源画面不足')
    return Image.frombytes('RGB',(720,1280),raw)

def produce(tmp,case,axis,assets):
    topic=case['topic']
    b=case['plan']['brief']
    area=r.span(case,'reveal')
    cut=area['endExclusive']
    trans=axis=='transition'
    start,count=(cut-45,90) if trans else (area['start'],120)
    def scene(index,variant=False):
        s=b['shots'][index]
        obj=Variant(topic,s,assets[s['asset']],-50 if variant and axis=='composition' else 0)
        if variant:obj.axis=axis
        return obj
    a=scene(1);bscene=scene(2) if trans else scene(1,True)
    src=r.FINAL/topic
    movie=src/(topic+'.mp4')
    output=tmp/'pair.mp4'
    encoder=subprocess.Popen([pic.FF,'-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','1440x1280',
      '-framerate','30','-i','pipe:0','-ss',str(start/30),'-t',str(count/30),'-i',src/'mix.wav',
      '-map','0:v','-map','1:a','-vf','scale=1080:960:flags=lanczos,setsar=1','-pix_fmt','yuv420p',
      '-c:v','libx264','-threads','5','-preset','veryfast','-crf','14','-c:a','aac','-b:a','192k','-movflags','+faststart',output],stdin=subprocess.PIPE)
    decoder=input_stream(movie,start,count)
    changed=[];worst=0.;leftSum=hashlib.sha256();rightSum=hashlib.sha256()
    try:
        if trans:
            tail=a.frame(a.frames-9)
            head=bscene.frame(8)
        for i in range(count):
            f=start+i
            ref=read_frame(decoder)
            if trans:
                left=a.frame(f-area['start']) if f<cut else bscene.frame(f-cut)
                right=left.copy()
                if cut-8<=f<cut+8:
                    # Blend only the transition window. Do not re-time adjacent shots.
                    blend=Image.blend(tail,head,art.ease((f-cut+9)/17))
                    right.paste(blend.crop((0,135,720,896)),(0,135))
            else:
                left=a.frame(i);right=bscene.frame(i)
            if i in (15,40,count-15):
                # F2 delivery has been compressed and upscaled. Compare shape and luma within a tolerance.
                d=np.asarray(ImageChops.difference(left.crop((0,0,720,930)),ref.crop((0,0,720,930))))
                worst=max(worst,float(d.mean()))
            check(not ImageChops.difference(left.crop((0,945,720,1280)),right.crop((0,945,720,1280))).getbbox(),'字幕区变化')
            lower=ref.crop((0,945,720,1280))
            for img in (left,right):img.paste(lower,(0,945))
            if ImageChops.difference(left,right).getbbox():changed.append(i)
            leftSum.update(left.tobytes());rightSum.update(right.tobytes())
            pair=Image.new('RGB',(1440,1280))
            pair.paste(left);pair.paste(right,(720,0))
            encoder.stdin.write(pair.tobytes())
            if i==(44 if trans else 54):
                pair.resize((540,480),Image.Resampling.LANCZOS).save(tmp/'example.jpg',quality=92)
    finally:
        encoder.stdin.close()
        decoder.stdout.close()
        encoder.wait();decoder.wait()
    check(encoder.returncode==decoder.returncode==0 and changed,'对照编码失败或完全相同')
    check(worst<7,'原片与基准画面偏离 '+str(worst))
    if axis=='motion':check(0 not in changed and count-1 not in changed,'运动端点发生变化')
    if trans:check(min(changed)>=37 and max(changed)<53,'过渡超出切口')
    pic.verify(output,dict(fps=[30,1],samples=count*1600),count,(1080,960),True)
    meta=dict(id=topic+'-'+axis,topic=topic,axis=axis,source=case['package'],plan=case['plan']['id'],
        shot='reveal',nextShot='roots' if trans else None,frames=count,start=start,parameters=PARAMS[axis],
        question=r.AXES[axis][1],counterexample=r.AXES[axis][2],skill=r.SKILL_PIN,
        baselineRaw=leftSum.hexdigest(),candidateRaw=rightSum.hexdigest(),maxReferenceMAE=worst,
        sharedAudio=wf.digest(src/'mix.wav'),sharedCaptions=wf.digest(movie),changed=[min(changed),max(changed)],
        video=wf.digest(output),image=wf.digest(tmp/'example.jpg'),verified=True)
    return meta

def build():
    check(wf.digest(Path(art.__file__))==ART and wf.digest(Path(pic.art.__file__))==BASE,'绘制程序版本变化')
    check(wf.digest(r.SKILL)==r.SKILL_PIN,'Skill 版本变化')
    pairs=[]
    with wf.exclusive(WORK):
        for topic in r.PINS:
            case=r.source(topic)
            check(r.audit(case)['passed'],'交付包需先修复')
            assets=ex.preflight(case['plan'])
            for axis in r.AXES:
                version=wf.key([case['package'],wf.digest(Path(__file__)),ART,BASE,r.SKILL_PIN,axis,wf.digest(pic.FF)])
                dest=WORK/version[:20]
                if not dest.exists():
                    with tempfile.TemporaryDirectory(dir=WORK) as td:
                        tmp=Path(td)/'render';tmp.mkdir()
                        meta=produce(tmp,case,axis,assets)
                        meta.update(folder=dest.name,engine=version)
                        meta['hash']=wf.key(meta)
                        wf.atomic(tmp/'record.json',meta)
                        tmp.rename(dest)
                record=wf.read(dest/'record.json')
                check(record['engine']==version and record['video']==wf.digest(dest/'pair.mp4') and
                      record['hash']==wf.key({k:v for k,v in record.items() if k!='hash'}),'对照漂移')
                print(record['id'],record['changed'],round(record['maxReferenceMAE'],2),flush=True)
                pairs.append(record)
        wf.atomic(WORK/'suite.json',dict(version=wf.key(pairs),pairs=pairs))
if __name__=='__main__':build()
