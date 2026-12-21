"""E1 single-writer local render queue. Does not modify D3/D4 indexes."""
import copy, math, json, os, re, threading, time, wave
from pathlib import Path
import numpy as np
from . import voiceflow as wf, picture as pic, watch, episode, studio

ROOT=wf.HOME/'task-work'
NAMES=('lantern','quiz')
def check(value,why):
    if not value:raise ValueError(why)

def inside(root,path):
    p=Path(path).resolve()
    check(p.is_relative_to(root.resolve()),'文件不在项目范围内')
    return p

def sha_file(p,h):
    check(wf.digest(p)==h,'素材校验失败，请先修复原文件')
    return p

class Source:
    def __init__(self,name):
        self.name=name
        self.meta=watch.info(name)
        r=wf.read(pic.ROOT/(name+'-latest.json'))
        self.paths={}
        for node,field,k in [('sequence','clean','clean.mp4'),('deliver','video','episode.mp4')]:
            self.paths[field]=(inside(pic.ROOT,r[field]),r['nodes'][node]['outputs'][k])
        for k in ('voice','music','sfx','master'):
            self.paths[k]=(inside(pic.ROOT,Path(r['stems'])/(k+'.wav')),r['nodes']['sound']['outputs'][k+'.wav'])
        self.timeline=wf.read(inside(pic.ROOT,Path(r['receipt']).with_name('timeline.json')))
        check(r['version']==self.meta['version']==self.timeline['version'] and
              r['sha256']==self.meta['sha256'] and self.meta['fps']==30,'D4 版本不一致')
        self.hash=wf.key([self.meta,self.timeline,{k:h for k,(_,h) in self.paths.items()}])
        self.shots={s['id']:s for s in self.meta['shots']}
        self.lines={s['id']:s for s in self.meta['cues']}
    def get(self,k):return sha_file(*self.paths[k])

    def notes(self,doc):
        check(isinstance(doc,dict) and doc.get('format')=='shot-notes-1','请选择 D4 审片页导出的 JSON')
        rows=doc.get('notes')
        check(isinstance(rows,list) and 0<len(rows)<=100,'批注数量须在 1 至 100 之间')
        edits=[]; manual=[]; skipped=0
        for row in rows:
            check(isinstance(row,dict) and row.get('project') in NAMES,'批注来源无效')
            if row['project']!=self.name:
                skipped+=1;continue
            check(row.get('sha256')==self.meta['sha256'] and row.get('version')==self.meta['version'],'批注不属于此原版')
            shot=self.shots.get(row.get('shot'))
            f=row.get('frame')
            check(shot and type(f) is int and shot['start']<=f<shot['end'] and
                  type(row.get('offset')) is int and row['offset']==f-shot['start'] and
                  row.get('visual')==shot['key'],'批注帧号、镜内位置或画面指纹不符')
            text=row.get('text')
            check(isinstance(text,str) and len(text)<=600,'批注内容无效')
            m=re.fullmatch(r'(中文|饱和度|配乐|音效)\s*[:：=]\s*(.+)',text.strip())
            if not m:
                manual.append(dict(frame=f,text=text));continue
            label,v=m.groups()
            if label=='中文':
                cue=next((c for c in self.lines.values() if c['start']<=f/30<c['end']),None)
                check(cue,'请在中文字幕可见时标记')
                key='zh/'+cue['id']
            else:
                key={'饱和度':'grade/'+shot['id'],'配乐':'music','音效':'sfx'}[label]
                num=re.fullmatch(r'([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(dB)?',v,re.I)
                check(num and not (label=='饱和度' and num[2]),'参数值格式有误')
                v=float(num[1])
            edits.append(dict(key=key,value=v))
        check(edits or manual,'文件中没有当前项目的意见')
        return dict(edits=edits,manual=manual,skipped=skipped)

    def default(self,k):
        if k in ('music','sfx'):return 0.
        if k.startswith('zh/') and k[3:] in self.lines:return self.lines[k[3:]]['zh']
        if k.startswith('grade/') and k[6:] in self.shots:return 1.
        raise ValueError('未知字幕或镜头')
    def merge(self,before,edits):
        check(isinstance(edits,list) and 0<len(edits)<=100,'请先填写修改项')
        changes={}; cfg=before.copy(); seen={}
        for edit in edits:
            check(isinstance(edit,dict) and isinstance(edit.get('key'),str),'修改格式错误')
            k=edit['key'];v=edit.get('value')
            default=self.default(k)
            if isinstance(default,str):
                check(isinstance(v,str) and v.strip() and len(v)<=45 and not re.search(r'[{}\\\x00-\x1f]',v),'中文须为单行纯文本')
                v=v.strip()
            else:
                lo,hi=(0,2) if k.startswith('grade/') else (-24,6)
                check(type(v) in (float,int) and math.isfinite(v) and lo<=v<=hi,f'参数范围 {lo} 到 {hi}')
                v=float(v)
            check(k not in seen or seen[k]==v,'同一位置的修改互相冲突')
            seen[k]=v
            old=before.get(k,default)
            if old!=v:changes[k]=[old,v]
            if default==v:cfg.pop(k,None)
            else:cfg[k]=v
        check(changes,'修改值和当前版本相同')
        return cfg,changes

class Cancelled(Exception):pass

def render(src,cfg,cache,progress):
    """Reuse D4 clean, stems and subtitle composer. All new files stay in cache."""
    b=studio.Build(cache)
    t=copy.deepcopy(src.timeline)
    progress('核对素材',5)
    clean=src.get('clean')
    mix=src.get('master')
    for c in t['cues']:c['zh']=cfg.get('zh/'+c['id'],c['zh'])
    progress('生成字幕',18)
    vo=[dict(start=c['at'],stop=c['spoken_end']) for c in t['cues']]
    engine=wf.key([wf.digest(Path(episode.__file__)),wf.digest(Path(__file__)),wf.digest(pic.FF),
                   wf.digest(Path(episode.titles.__file__)),*[wf.digest(Path('C:/Windows/Fonts')/x) for x in pic.art.FILES]])
    sub=b.stage('subtitles',[engine,t['cues']],['English.srt','Chinese.srt','Bilingual.ass'],
                lambda tmp:episode.subtitles(tmp,t,vo))
    progress('调节混音',32)
    if {'music','sfx'} & cfg.keys():
        def audio(tmp):
            data=np.zeros((t['samples'],2),float)
            for k in ('voice','music','sfx'):
                with wave.open(str(src.get(k))) as w:
                    check(w.getparams()[:4]==(2,2,48000,t['samples']),'分轨格式不符')
                    data+=np.frombuffer(w.readframes(t['samples']),'<i2').reshape(-1,2)*10.**(cfg.get(k,0)/20)
            data*=min(1.,30600/max(1,np.max(np.abs(data))))
            with wave.open(str(tmp/'mix.wav'),'wb') as w:
                w.setparams((2,2,48000,t['samples'],'NONE','NONE'))
                w.writeframes(np.rint(data).astype('<i2').tobytes())
        mix=b.stage('audio',[engine,src.hash,cfg.get('music',0),cfg.get('sfx',0)],['mix.wav'],audio)/'mix.wav'
    progress('合成画面',47)
    effects={k:v for k,v in cfg.items() if k.startswith('grade/')}
    if effects or any(k.startswith('zh/') for k in cfg):
        def burn(tmp):
            (tmp/'Bilingual.ass').write_bytes((sub/'Bilingual.ass').read_bytes())
            vf=[]
            for k,x in sorted(effects.items()):
                s=src.shots[k[6:]]
                vf.append(f"eq=saturation={x}:enable='between(n,{s['start']},{s['end']-1})'")
            vf.extend(['scale=1080:1920:flags=lanczos:in_color_matrix=bt601:out_color_matrix=bt709','setsar=1',
                     'ass=Bilingual.ass','format=yuv420p',f"fade=t=out:st={max(0,t['samples']/48000-.49)}:d=0.48"])
            pic.command(tmp,'-i',clean,'-vf',','.join(vf),'-an','-c:v','libx264','-preset','veryfast','-threads','7',
                    '-crf','15','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','picture.mp4')
        picture=b.stage('picture',[engine,src.hash,b.nodes['subtitles']['path'],effects],['picture.mp4'],burn)/'picture.mp4'
    else:picture=src.get('video')
    progress('封装候选',76)
    def mux(tmp):
        pic.command(tmp,'-i',picture,'-i',mix,'-map','0:v:0','-map','1:a:0','-c:v','copy',
                    '-c:a','aac','-b:a','256k','-movflags','+faststart','episode.mp4')
        pic.verify(tmp/'episode.mp4',t,t['frames'],(1080,1920),True)
    dest=b.stage('video',[engine,wf.digest(picture),wf.digest(mix)],['episode.mp4'],mux)
    progress('校验交付',96)
    return dict(files={k:dict(path=p.relative_to(cache).as_posix(),sha=wf.digest(p)) for k,p in
             [('mp4',dest/'episode.mp4'),('zh',sub/'Chinese.srt'),('en',sub/'English.srt')]},
             stages={k:v['hit'] for k,v in b.nodes.items()})

class Queue:
    def __init__(self,root=ROOT,renderer=render):
        self.root=Path(root);self.root.mkdir(exist_ok=True,parents=True)
        self.cache=self.root/'cache';self.cache.mkdir(exist_ok=True)
        self.index=self.root/'queue.json'
        self.cv=threading.Condition()
        self.renderer=renderer
        self.stopping=False
        self.sources={k:Source(k) for k in NAMES}
        self.state=wf.read(self.index) if self.index.exists() else dict(tasks={},projects={})
        for name,src in self.sources.items():
            rec=self.state['projects'].setdefault(name,dict(active='original',history=[],source=src.hash))
            check(rec['source']==src.hash,'原版发生变化，请先核对版本')
        for job in self.state['tasks'].values():
            if job['status']=='running':
                job.update(status='cancelled' if job.get('cancel') else 'queued',step='恢复中断的任务',percent=0)
                job['recoveries']+=1
        self.save()
    def save(self):
        wf.atomic(self.index,self.state)
    def record(self,kind,**extra):
        self.save()
        with (self.root/'events.jsonl').open('a',encoding='utf8') as out:
            out.write(wf.encode(dict(at=time.time(),event=kind,**extra))+'\n')
    def view(self):
        with self.cv:return copy.deepcopy(self.state)
    def source(self,name):
        check(name in self.sources,'未知项目')
        return self.sources[name]
    def task(self,key,name):
        row=self.state['tasks'].get(key)
        check(row and row['project']==name,'任务不存在')
        return row
    def artifact(self,name,key,kind,validate=True):
        with self.cv:
            src=self.source(name)
            if key=='original':
                check(kind=='mp4','原版仅提供成片')
                return src.get('video') if validate else src.paths['video'][0]
            row=self.task(key,name)
            check(row['status']=='ready','版本尚不可用')
            ref=row['result']['files'][kind]
            p=inside(self.cache,self.cache/ref['path'])
            return sha_file(p,ref['sha']) if validate else p
    def plan(self,d):
        name=d['project'];src=self.source(name)
        rec=self.state['projects'][name]
        check(d['source']==src.hash and d['base']==rec['active'],'页面版本已过期，请刷新')
        before={} if d['base']=='original' else self.task(d['base'],name)['config']
        cfg,changes=src.merge(before,d['edits'])
        key=wf.key([name,src.hash,d['base'],cfg])[:24]
        return dict(id=key,project=name,source=src.hash,base=d['base'],config=cfg,changes=changes)
    def action(self,op,d):
        with self.cv:
            name=d['project'];src=self.source(name);rec=self.state['projects'][name]
            if op=='notes':return src.notes(d['doc'])
            if op in ('plan','submit'):
                p=self.plan(d)
                if op=='plan':return p
                check(d.get('plan')==p['id'],'修改已变化，请重新预览')
                key=p['id']
                if key not in self.state['tasks']:
                    self.state['tasks'][key]=dict(p,status='queued',step='等待执行',percent=0,attempt=0,
                           recoveries=0,created=time.time(),cancel=False,error='')
                    self.record('submit',id=key)
                    self.cv.notify_all()
                return dict(id=key)
            if op in ('switch','undo'):
                check(d.get('base')==rec['active'],'当前版本已改变')
                target=d.get('id')
                if op=='undo':
                    check(rec['history'],'没有可回退的版本')
                    target=rec['history'][-1]
                check(target!=rec['active'],'已在此版本')
                for kind in (['mp4'] if target=='original' else ['mp4','zh','en']):self.artifact(name,target,kind)
                new=copy.deepcopy(rec)
                if op=='undo':new['history'].pop()
                else:new['history'].append(rec['active'])
                new['active']=target
                self.state['projects'][name]=new
                try:self.record(op,project=name,before=rec['active'],after=target)
                except OSError:
                    self.state=wf.read(self.index)
                    raise
                return dict(active=target)
            row=self.task(d['id'],name)
            if op=='retry':
                check(row['status'] in ('failed','cancelled'),'当前任务不能重试')
                row.update(status='queued',cancel=False,error='',percent=0,step='等待重试')
            elif op=='cancel':
                check(row['status'] in ('queued','running'),'当前任务不能取消')
                row['cancel']=True
                if row['status']=='queued':row.update(status='cancelled',step='已取消')
                else:row.update(step='当前步骤结束后取消')
            else:raise ValueError('未知操作')
            self.record(op,id=row['id']);self.cv.notify_all()
            return dict(id=row['id'])
    def next_job(self):
        return min((x for x in self.state['tasks'].values() if x['status']=='queued'),key=lambda x:x['created'],default=None)
    def run_one(self):
        with self.cv:
            row=self.next_job()
            if not row:return False
            row.update(status='running',step='开始',attempt=row['attempt']+1)
            self.record('start',id=row['id'],attempt=row['attempt'])
        def progress(step,percent):
            with self.cv:
                if row['cancel']:raise Cancelled()
                row.update(step=step,percent=percent)
                self.record('progress',id=row['id'],step=step,percent=percent)
        try:
            result=self.renderer(self.source(row['project']),row['config'],self.cache,progress)
            with self.cv:
                if row['cancel']:raise Cancelled()
                row.update(status='ready',percent=100,step='候选已就绪',result=result)
        except Cancelled:
            with self.cv:row.update(status='cancelled',step='已取消')
        except Exception as exc:
            with self.cv:row.update(status='failed',error=type(exc).__name__+' · '+str(exc)[:280],step='制作失败')
        with self.cv:self.record(row['status'],id=row['id'],error=row['error'])
        return True
    def loop(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.stopping or self.next_job() is not None)
                if self.stopping:return
            self.run_one()
    def start(self):
        self.worker=threading.Thread(target=self.loop,name='p2-render',daemon=True)
        self.worker.start()
    def close(self):
        with self.cv:self.stopping=True;self.cv.notify_all()
        self.worker.join()

