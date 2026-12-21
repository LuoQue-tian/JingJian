"""D5 local asset versions. Store immutable content; locks refer to exact records."""
from pathlib import Path
import argparse, json, re, shutil, tempfile, wave, math
from PIL import Image
from . import voiceflow as wf, nocturne as art

PROJECT=wf.HOME.parent
from .paths import ASSETS as ROOT
ID=re.compile(r'[a-z][a-z0-9-]*\.[a-z][a-z0-9-]*@[1-9][0-9]*')
def require(ok,reason):
    if not ok:raise ValueError(reason)

def file_at(root,path):
    p=(root/path).resolve()
    require(p.is_relative_to(root.resolve()),'Asset outside library')
    return p

def visual_assets(tmp):
    out=[]
    def add(key,title,tags,img,anchor,recipe,source='pipeline/nocturne.py'):
        path=tmp/(key.split('.')[1]+'.png')
        img.save(path)
        out.append(dict(id=key+'@1',kind=key.split('.')[0],title=title,tags=tags.split(),file=path.name,
           source=source,scope='internal-preview',sha256=wf.digest(path),size=list(img.size),
           anchor=anchor,recipe=recipe))
    add('prop.moon','月面光盘','月亮 逆光 冷暖对比 光源',art.moon(),[255,255],dict(generator='moon',seed=48))
    add('texture.frost','磨砂玻璃','玻璃 散射 纹理 遮罩',art.frost(),[0,0],dict(generator='frost',seed=145,opacity=.25))
    add('scene.night','月夜底景','夜色 构图 星空 植物 竖屏',art.background(),[360,619],dict(generator='background',seeds=[108,812]))
    add('part.wing','飞蛾右翅','琥珀 眼斑 翅膀 透明',art.wing(),[15,124],dict(generator='wing',mirror='left'))
    # Keep the original RGBA edges when lifting poses from the drawing surface.
    class Capture:
        def paste(self,sprite,xy,mask):self.img=sprite.copy()
    strip=Image.new('RGBA',(570*5,340*4))
    for i in range(20):
        surface=Capture()
        art.moth(surface,285,170,570,i/1.18/20,0)
        strip.paste(surface.img,(570*(i%5),340*(i//5)))
    add('character.moth','琥珀飞蛾','主角 飞蛾 眼斑 振翅 透明',strip,[285,170],
        dict(generator='moth',frames=20,cell=[570,340],columns=5,depends=['part.wing@1'],cyclesPerSecond=1.18))
    src=PROJECT/'production/library/catalog.json'
    r=wf.read(src)['prop.scarf@1']
    f=src.parent/r['file']
    require(wf.digest(f)==r['sha256'],'Original scarf changed')
    with Image.open(f) as im:
        add('prop.scarf','红围巾','线索 流苏 金线 围巾 透明',im,[55,50],
            dict(frames=r['frames'],columns=30,cell=r['cell'],original_anchor=r['anchor'],original_sha256=r['sha256']),
            'production/library/scarf-v1.png')
    return out

def inspect(root,record):
    require(ID.fullmatch(record['id']) and record['kind']==record['id'].split('.')[0],'Invalid asset id')
    require(record['scope']=='internal-preview','Scope not approved')
    require(record['title'] and isinstance(record['tags'],list) and record['tags'],'Invalid metadata')
    path=file_at(root,record['file'])
    require(record['sha256']==wf.digest(path),'Corrupted '+record['id'])
    if path.suffix=='.png':
        with Image.open(path) as image:
            image.load()
            require(list(image.size)==record['size'],'Changed dimensions')
            spec=record['recipe']
            w,h=spec.get('cell',image.size)
            x,y=record['anchor']
            require(0<=x<w and 0<=y<h,'Bad anchor')
            if 'frames' in spec:
                require(w*spec['columns']==image.width and math.ceil(spec['frames']/spec['columns'])*h==image.height,'Atlas mismatch')
    elif path.suffix=='.wav':
        with wave.open(str(path)) as w:
            require(w.getnchannels() in (1,2) and w.getframerate()==48000 and w.getsampwidth()==2 and
                    w.getnframes()>0 and abs(w.getnframes()/48000-record['duration'])<.002,'Bad audio')
    else:raise ValueError('Unknown asset format')
    return path

def install(root,tmp,entries):
    proposed={}
    for item in entries:
        r=dict(item)
        key=r['id']
        require(key not in proposed,'Duplicate asset')
        src=inspect(tmp,r)
        r['source_sha256']=wf.digest(file_at(PROJECT,r['source']))
        r['file']='objects/'+r['sha256']+src.suffix
        proposed[key]=(r,src)
    root.mkdir(parents=True,exist_ok=True)
    (root/'objects').mkdir(exist_ok=True)
    (root/'records').mkdir(exist_ok=True)
    old=wf.read(root/'catalog.json') if (root/'catalog.json').exists() else {}
    for key,(r,_) in proposed.items():
        if key in old:require(old[key]==r,'Asset changed without a version bump: '+key)
        target=root/'records'/(key+'.json')
        if target.exists():require(wf.read(target)==r,'Version already used: '+key)
        for dep in r['recipe'].get('depends',[]):require(dep in proposed or dep in old,'Missing '+dep)
    for key,(r,src) in proposed.items():
        obj=file_at(root,r['file'])
        if not obj.exists():
            with tempfile.NamedTemporaryFile(dir=obj.parent,delete=False) as f:
                with src.open('rb') as source:shutil.copyfileobj(source,f)
            Path(f.name).replace(obj)
        inspect(root,r)
        if key not in old:wf.atomic(root/'records'/(key+'.json'),r)
        old[key]=r
    wf.atomic(root/'catalog.json',old)
    return old

def build(root=ROOT,visual_only=False):
    with wf.exclusive(root),tempfile.TemporaryDirectory(dir=root) as temp:
        tmp=Path(temp)
        entries=visual_assets(tmp)
        if not visual_only:
            from .tools.audio_assets import build as audio
            entries.extend(audio(tmp))
        return install(root,tmp,entries)

def select(keys,root=ROOT,scope='internal-preview'):
    catalog=wf.read(root/'catalog.json')
    locked={}
    def visit(key,parents):
        require(key in catalog and ID.fullmatch(key),'Unknown asset '+key)
        require(key not in parents,'Asset cycle')
        if key in locked:return
        r=catalog[key]
        require(r['id']==key and wf.read(root/'records'/(key+'.json'))==r,'Record drift')
        require(scope==r['scope'],'No permission for '+scope)
        inspect(root,r)
        for dep in r['recipe'].get('depends',[]):visit(dep,parents|{key})
        locked[key]=wf.key(r)
    for k in keys:visit(k,set())
    return locked

def resolve(lock,root=ROOT,scope='internal-preview'):
    require(lock==select(lock,root,scope),'Asset lock has changed')
    catalog=wf.read(root/'catalog.json')
    return {key:file_at(root,catalog[key]['file']) for key in lock}

def audit(root=ROOT):
    catalog=wf.read(root/'catalog.json')
    select(catalog,root)
    return dict(count=len(catalog),catalog=wf.key(catalog),source_drift=[k for k,v in catalog.items()
          if not file_at(PROJECT,v['source']).exists() or wf.digest(file_at(PROJECT,v['source']))!=v['source_sha256']])

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['build','visual','audit','search'])
    ap.add_argument('text',nargs='?',default='')
    a=ap.parse_args()
    if a.action in ('build','visual'):build(visual_only=a.action=='visual')
    if a.action=='search':
        for k,r in wf.read(ROOT/'catalog.json').items():
            if a.text.casefold() in (k+r['title']+' '.join(r['tags'])).casefold():print(k,r['title'])
    else:print(wf.encode(audit()))

