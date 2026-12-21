"""Versioned local cuts. All clip and subtitle coordinates use [in, out) at 30 fps."""
import copy
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import uuid4
from . import cut_media as m
from .desk_core import authorize, check, FPS


def seconds(text):
    check(re.fullmatch(r'\d{1,6}(?:\.\d{1,5})?',str(text).strip()),'请输入非负秒数，可带小数')
    return round(float(text)*FPS)


def valid(rows,sources):
    check(type(rows) is list and len(rows)<=64,'每条时间线最多 64 段')
    from .native_review import validate
    for c in rows:
        check(type(c) is dict and set(c)-{'review'}=={'source','a','b'} and all(type(c[k]) is int for k in ('source','a','b'))
              and 0<=c['source']<len(sources) and 0<=c['a']<c['b']<=sources[c['source']]['frames'],
              '片段越界，请检查素材和入出点')
        if 'review' in c:validate(c['review'])


def phrase(text):
    text=re.sub(r'\s+','',text.strip().rstrip('。'))
    for i,w in enumerate('一二三四五六七八九',1):
        text=text.replace('第'+w+'段','第'+str(i)+'段')
    start=re.fullmatch(r'(?:把|将)?第(\d+)段(开头|结尾)(?:剪掉|去掉|删掉)(\d+(?:\.\d+)?)秒',text)
    if start:
        i,side,value=start.groups()
        return 'shorten',int(i)-1,(side,seconds(value))
    for pattern,kind in [(r'删除第(\d+)段','delete'),(r'(?:把|将)?第(\d+)段移到第(\d+)段','move'),
                         (r'在第(\d+)段第(\d+(?:\.\d+)?)秒分割','split')]:
        match=re.fullmatch(pattern,text)
        if match:
            arg=seconds(match[2]) if kind=='split' else int(match[2])-1 if kind=='move' else None
            return kind,int(match[1])-1,arg
    raise ValueError('本地指令示例：把第1段开头剪掉2秒、在第1段第3秒分割、把第2段移到第1段、删除第2段')


def modify(rows,kind,i,arg=None):
    check(type(i) is int and 0<=i<len(rows),'请选择有效片段')
    result=copy.deepcopy(rows)
    c=result[i]
    if kind=='shorten':
        side,n=arg
        check(n>0 and c['b']-c['a']>n,'裁剪后至少保留一帧')
        if side=='开头':c['a']+=n
        else:c['b']-=n
    elif kind=='trim':
        c['a'],c['b']=arg
    elif kind=='delete':
        result.pop(i)
    elif kind=='move':
        check(type(arg) is int and 0<=arg<len(rows),'已经到达时间线边界')
        result.insert(arg,result.pop(i))
    elif kind=='split':
        check(type(arg) is int and 0<arg<c['b']-c['a'],'请把播放头移到片段内部')
        point=c['a']+arg
        result.insert(i+1,dict(c,a=point))
        c['b']=point
    else:
        raise ValueError('不支持的剪辑动作')
    return result


OPS={
    'timeline':('view',(),None,False),
    'suggest':('view',('text',),None,False),
    'preview':('view',('start','end'),None,False),
    'confirm':('edit',('token',),None,True),
    'edit':('edit',('kind','i','arg'),None,True),
    'rollback':('edit',(),None,True),
    'export':('export',('target',),None,True),
}


class Project:
    def __init__(self,*,edit=False,export=False):
        self.grants=dict(view=True,edit=edit is True,export=export is True)
        self.sources=[]
        self.rows=[]
        self.history=[]
        self.indices={}
        self.version=uuid4().hex
        self.pending=None
        self.path=None
        self.stamp=None
        self.dirty=False

    def touch(self):
        self.dirty=True
        self.version=uuid4().hex
        self.pending=None

    def replace(self,rows):
        check(self.grants['edit'],'未授权编辑')
        valid(rows,self.sources)
        check(rows!=self.rows,'时间线没有变化')
        self.history=(self.history+[self.rows])[-40:]
        self.rows=copy.deepcopy(rows)
        self.touch()

    def add(self,paths):
        check(self.grants['edit'] and 0<len(paths)<=64-len(self.sources),'单工程最多导入 64 个素材')
        check(len(paths)+len(self.rows)<=64,'时间线最多 64 段')
        files=[m.inspect(p) for p in paths]
        offset=len(self.sources)
        self.sources+=files
        self.replace(self.rows+[dict(source=offset+i,a=0,b=s['frames']) for i,s in enumerate(files)])

    def full(self,i):
        check(0<=i<len(self.sources),'请选择素材')
        self.replace(self.rows+[dict(source=i,a=0,b=self.sources[i]['frames'])])

    def timeline(self):
        t=0; out=[]
        for c in self.rows:
            end=t+c['b']-c['a']
            out.append(dict(start=t,end=end,clip=copy.deepcopy(c)))
            t=end
        return out

    def call(self,op,*,version=None,**args):
        authorize(OPS,self.grants,op,args)
        if op=='timeline':return self.timeline()
        check(version==self.version,'工程已改变，请重新检查')
        if op=='rollback':
            check(self.history,'没有可撤销的操作')
            self.rows=self.history.pop()
            self.touch()
        elif op=='edit':
            self.replace(modify(self.rows,**args))
        elif op=='suggest':
            self.pending=None
            kind,i,arg=phrase(args['text'])
            return self.propose(modify(self.rows,kind,i,arg))
        elif op=='confirm':
            check(self.pending and self.pending[:2]==(self.version,args['token']),'建议已失效，请重新生成')
            self.replace(self.pending[2])
        elif op=='preview':
            check(self.rows,'时间线为空')
            return m.preview(self.sources,self.timeline(),args['start'],args['end'],version)
        elif op=='export':
            check(self.rows,'时间线为空')
            return m.export(self.sources,self.rows,args['target'])

    def propose(self,rows):
        valid(rows,self.sources)
        check(rows!=self.rows,'操作没有改变时间线')
        token=uuid4().hex
        self.pending=(self.version,token,copy.deepcopy(rows))
        return dict(version=self.version,token=token,rows=rows)

    def topics(self,i,path,term):
        check(self.grants['edit'] and 0<=i<len(self.sources),'请先选中带字幕的原片')
        src=self.sources[i]
        old=self.indices.get(str(i))
        if path is not None and (not old or old['srtSha']!=m.digest(m.local(path,'.srt'))):
            self.indices[str(i)]=m.index(src,path)
            self.touch()
        else:m.verify(src)
        return m.recommend(src,self.indices.get(str(i)),term)

    def save(self,path):
        path=Path(path).resolve()
        check(path.suffix.lower()=='.jjcut','工程扩展名应为 .jjcut')
        def safe():
            if self.path==path:
                check(path.exists() and m.digest(path)==self.stamp,'磁盘工程变动，请另存新版本')
            else:check(not path.exists(),'请另取文件名，已有工程不会被覆盖')
        safe()
        src=[dict(s,path=os.path.relpath(s['path'],path.parent) if Path(s['path']).drive==path.drive else s['path'])
             for s in self.sources]
        body=dict(format='jjcut-1',sources=src,rows=self.rows,history=self.history,indices=self.indices)
        with NamedTemporaryFile('w',dir=path.parent,encoding='utf8',delete=False) as f:
            json.dump(body,f,ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        tmp=Path(f.name)
        try:
            safe()
            if self.path==path:os.replace(tmp,path)
            else:tmp.rename(path)
        finally:tmp.unlink(missing_ok=True)
        self.path=path
        self.stamp=m.digest(path)
        self.dirty=False

    @classmethod
    def open(cls,path):
        path=m.local(path,'.jjcut')
        check(path.stat().st_size<32*1024*1024,'工程过大')
        stamp=m.digest(path)
        data=json.loads(path.read_text('utf8'))
        p=cls(edit=True,export=True)
        check(data['format']=='jjcut-1' and len(data['sources'])<=64 and len(data['history'])<=40,'工程版本或大小不符')
        for s in data['sources']:
            got=m.inspect(path.parent/s['path'])
            if 'layers' in s:
                check(type(s['layers']) is str and re.fullmatch('[0-9a-f]{64}',s['layers']),'缺少分层版本指纹')
                from .layers import open_project
                check(Path(got['path']).name=='monitor.mp4','分层路径错误')
                got=open_project(Path(got['path']).parent,s['layers']).sources[0]
            check(got==dict(s,path=got['path']),'源视频已被替换，请恢复原素材')
            p.sources.append(got)
        for r in [data['rows'],*data['history']]:valid(r,p.sources)
        for k,idx in data['indices'].items():
            check(k.isdigit() and int(k)<len(p.sources),'索引引用无效')
            src=p.sources[int(k)]
            cuts=idx['cuts']
            check(idx['sourceSha']==src['sha'] and cuts==sorted(set(cuts)) and cuts[0]==0 and cuts[-1]==src['frames']
                  and all(type(n) is int for n in cuts) and all(type(a) is type(b) is int and 0<=a<b and
                  isinstance(t,str) for a,b,t in idx['cues']),'索引无效')
        p.indices=data['indices'];p.history=data['history'];p.rows=data['rows']
        p.path=path;p.stamp=stamp
        return p
