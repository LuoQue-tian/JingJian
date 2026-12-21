"""E2. Isolated draft branches over the E1 renderer and D5 library."""
import copy, time, uuid, wave
from pathlib import Path
import numpy as np
from PIL import Image
from . import jobs, shelf, studio, voiceflow as wf, picture as pic
from .jobs import check

ROOT=wf.HOME/'draft-work'
SLOTS={'visual':('character','prop','part'),'fx':('sfx',)}

def catalog():
    items=wf.read(shelf.ROOT/'catalog.json')
    return {k:dict(title=r['title'],slot=slot,version=wf.key(r),tags=r['tags'])
            for k,r in items.items() for slot,kinds in SLOTS.items()
            if r['kind'] in kinds and r['scope']=='internal-preview'}

def pin(src,slots):
    check(isinstance(slots,dict) and len(slots)<=2*len(src.shots),'镜头素材数量错误')
    items=catalog()
    for k,item in slots.items():
        kind,_,shot=k.partition('/')
        check(shot in src.shots and item in items and items[item]['slot']==kind,'素材类型或镜头不匹配')
    return shelf.select(slots.values()) if slots else {}

def validate(src,cfg):
    slots=cfg.get('_slots',{})
    check(pin(src,slots)==cfg.get('_lock',{}),'素材锁不一致，请恢复原素材')
    return shelf.resolve(cfg['_lock']) if slots else {}

def thumbnail(item):
    check(item in catalog(),'未收录')
    path=shelf.resolve(shelf.select([item]))[item]
    if path.suffix=='.wav':return 'audio/wav',path.read_bytes()
    from io import BytesIO
    out=BytesIO()
    sprite(path,wf.read(shelf.ROOT/'catalog.json')[item],0).save(out,'PNG')
    return 'image/png',out.getvalue()

def sprite(path,record,index):
    recipe=record['recipe']
    with Image.open(path) as src:
        w,h=recipe.get('cell',src.size)
        col=recipe.get('columns',1)
        x,y=index%col*w,index//col*h
        im=src.crop((x,y,x+w,y+h)).convert('RGBA')
    im.thumbnail((124,88),Image.Resampling.LANCZOS)
    return im

def overlay(tmp,src,slots,paths):
    records=wf.read(shelf.ROOT/'catalog.json')
    args=['-i',src.get('clean')]
    chain=[]
    for idx,(k,item) in enumerate(sorted(slots.items()),1):
        shot=src.shots[k.split('/')[1]]
        a,b=shot['start'],shot['end']
        record=records[item]
        recipe=record['recipe']
        frames=recipe.get('frames',1)
        rate=recipe.get('cyclesPerSecond',30/frames)*frames
        # Rasterize only poses used by this shot. Timestamp relative to shot, not film.
        with Image.open(paths[item]) as atlas:
            w,h=recipe.get('cell',atlas.size)
            cols=recipe.get('columns',1)
            for n in range(min(frames,1+int((b-a)*rate/30))):
                x,y=n%cols*w,n//cols*h
                im=atlas.crop((x,y,x+w,y+h)).convert('RGBA')
                im.thumbnail((124,88),Image.Resampling.LANCZOS)
                im.save(tmp/f'{idx}-{n:04d}.png')
        args+=['-stream_loop','-1','-framerate',str(rate),'-i',f'{idx}-%04d.png']
        start='0:v' if idx==1 else 'v'+str(idx-1)
        chain.append(f'[{idx}:v]fps=30,trim=end_frame={b-a},format=rgba,fade=in:s=0:n=8:alpha=1,'
                     f'fade=out:s={b-a-9}:n=8:alpha=1,setpts=PTS+{a}/(30*TB)[p{idx}]')
        chain.append(f"[{start}][p{idx}]overlay=W-w-36:76:repeatlast=0:enable='between(n,{a},{b-1})'[v{idx}]")
    pic.command(tmp,*args,'-filter_complex',';'.join(chain),'-map',f'[v{len(slots)}]','-an',
                '-frames:v',str(src.meta['frames']),'-c:v','libx264','-threads','5','-preset','veryfast',
                '-crf','13','-pix_fmt','yuv420p','clean.mp4')

def accents(tmp,src,slots,paths):
    def read(path):
        with wave.open(str(path)) as w:
            check(w.getparams()[:3]==(2,2,48000),'音效需要 48kHz 双声道 PCM16')
            return np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,2).astype(float)
    data=read(src.get('sfx'))
    for k,item in slots.items():
        shot=src.shots[k.split('/')[1]]
        a=shot['start']*1600
        fx=read(paths[item])[:shot['end']*1600-a]
        n=min(len(fx),960)
        fx[-n:]*=np.linspace(1,0,n)[:,None]
        data[a:a+len(fx)]+=.36*fx
    with wave.open(str(tmp/'sfx.wav'),'wb') as w:
        w.setparams((2,2,48000,len(data),'NONE','NONE'))
        w.writeframes(np.rint(data).clip(-32768,32767).astype('<i2').tobytes())

def render(src,cfg,cache,progress):
    progress('验证版本与素材',2)
    paths=validate(src,cfg)
    cfg=cfg.copy()
    slots=cfg.pop('_slots',{})
    lock=cfg.pop('_lock',{})
    if not slots:return jobs.render(src,cfg,cache,progress)
    branch=copy.copy(src)
    branch.paths=src.paths.copy()
    stages=studio.Build(cache)
    engine=wf.digest(Path(__file__))
    for slot,key,file,fn in [('visual','clean','clean.mp4',overlay),('fx','sfx','sfx.wav',accents)]:
        chosen={k:v for k,v in slots.items() if k.startswith(slot+'/')}
        if not chosen:continue
        if key=='clean':cfg.setdefault('grade/'+next(iter(src.shots)),1.)
        else:cfg.setdefault('sfx',0.)
        progress('合成镜头元素' if key=='clean' else '加入镜头音效',8 if key=='clean' else 18)
        dest=stages.stage(slot,[engine,src.hash,chosen,lock],[file],lambda tmp:fn(tmp,src,chosen,paths))/file
        branch.paths[key]=(dest,wf.digest(dest))
    branch.hash=wf.key([engine,src.hash,slots,lock])
    result=jobs.render(branch,cfg,cache,lambda step,p:progress(step,22+int(.77*p)))
    result['stages'].update({k:v['hit'] for k,v in stages.nodes.items()})
    return result

class Queue(jobs.Queue):
    def __init__(self,root=ROOT,renderer=render):
        super().__init__(root,renderer)
        self.state.setdefault('drafts',{})
        self.save()

    def config(self,name,key):
        if key=='original':return {}
        task=self.task(key,name)
        check(task['status']=='ready','底版不可用')
        return task['config']

    def draft(self,d):
        row=self.state['drafts'].get(d['draft'])
        check(row and row['project']==d['project'],'草稿不属于此项目')
        check(row['rev']==d['rev'],'草稿已在另一页面更新，请重新载入')
        check(row['source']==self.source(d['project']).hash,'源版本已变更')
        return row

    def persist(self,row):
        self.state['drafts'][row['id']]=row
        try:self.record('draft',id=row['id'],revision=row['rev'])
        except OSError:
            self.state=wf.read(self.index)
            raise
        return copy.deepcopy(row)

    def action(self,op,d):
        with self.cv:
            name=d['project']
            src=self.source(name)
            if op=='create':
                title=d['title']
                check(isinstance(title,str) and 0<len(title.strip())<=48,'请输入 1–48 字草稿名')
                base=d['base']
                check(base==self.state['projects'][name]['active'],'当前版本已更新，请刷新')
                cfg=self.config(name,base)
                validate(src,cfg)
                return self.persist(dict(id=uuid.uuid4().hex,title=title.strip(),project=name,base=base,
                    source=src.hash,rev=1,updated=time.time(),edits={},slots=cfg.get('_slots',{}),lock=cfg.get('_lock',{})))
            if op=='save':
                old=self.draft(d)
                edits=d['edits']
                check(isinstance(edits,dict) and len(edits)<=100,'修改项格式错误')
                for k,v in edits.items():
                    default=src.default(k)
                    check((isinstance(default,str) and isinstance(v,str) and len(v)<=45) or
                          (not isinstance(default,str) and type(v) in (int,float) and np.isfinite(float(v))),'修改值格式错误')
                slots=d['slots']
                lock=pin(src,slots)
                check(all(old['lock'].get(k,h)==h for k,h in lock.items()),'锁定素材的记录已变化')
                check(d['versions']=={k:lock[k] for k in slots.values()},'素材版本已变化，请刷新')
                return self.persist(dict(old,edits=edits,slots=slots,lock=lock,updated=time.time(),rev=old['rev']+1))
            if op in ('switch','undo'):
                rec=self.state['projects'][name]
                target=d.get('id') if op=='switch' else (rec['history'] or ['original'])[-1]
                validate(src,self.config(name,target))
            return super().action(op,d)

    def plan(self,d):
        row=self.draft(d)
        name=row['project']
        src=self.source(name)
        before=self.config(name,row['base'])
        base={k:v for k,v in before.items() if not k.startswith('_')}
        edits=[dict(key=k,value=v) for k,v in row['edits'].items() if v!=base.get(k,src.default(k))]
        cfg,changes=src.merge(base,edits) if edits else (base,{})
        old=before.get('_slots',{})
        slots=row['slots']
        for k in sorted(old.keys()|slots.keys()):
            if old.get(k)!=slots.get(k):changes[k]=[old.get(k),slots.get(k)]
        check(changes,'尚无修改，请选择素材或调整参数')
        if slots:cfg.update(_slots=slots,_lock=row['lock'])
        validate(src,cfg)
        key=wf.key([name,src.hash,row['base'],cfg,wf.digest(Path(__file__))])[:24]
        return dict(id=key,project=name,source=src.hash,base=row['base'],config=cfg,changes=changes,
                    draft=row['id'],title=row['title'],rev=row['rev'])

