"""A session binds the user's choices, source cut, pinned comments and verified renditions."""
from copy import deepcopy
from pathlib import Path
from uuid import uuid4
from . import (storyboard as sb, voiceflow as wf, layers, layer_builder, cut_media as media,
               review_ops, review_render, native_review, montage)
from .cut_project import Project, check, valid

from .paths import STUDIO as ROOT
DEMO = media.DEMO/'Field.mp4'


def propose(text, online=False):
    draft = sb.propose(text, sb.AUDIENCES[0], online=online)
    draft.update(tone='style', lengths=[s['seconds'] for s in sb.review(draft)[2]['brief']['shots']])
    return draft


def create(draft, approval, progress=print, root=ROOT):
    producer = root/'producer'
    state = sb.produce(producer,draft,approval,
                       lambda status,i,n,node: progress(f'本机制作  {i}/{n}   {node}'))
    check(state['status']=='ready' and sb.delivery(producer,draft)['run']==state['run'],'创作版本异常')
    folder = root/uuid4().hex
    folder.mkdir()
    package = producer/state['package']
    if draft['style']=='guide':
        progress('正在生成独立背景、人物、标题与双语字幕轨')
        layer_builder.export(package,folder/'plates')
        project = layers.open_project(folder/'plates')
    else:
        project = Project(edit=True,export=True)
        project.add([package/(draft['word']+'.mp4')])
        at, rows = 0, []
        for length in draft['lengths']:
            rows.append(dict(source=0,a=at,b=at+length*30))
            at += length*30
        project.replace(rows)
    return Session.start(folder,project,dict(draft=draft,run=state['run'],plan=state['plan']),
                         Path(project.sources[0]['path']),progress)


def search(path, srt, theme, outline=None):
    project = Project(edit=True,export=True)
    project.add([path])
    if outline:
        src = project.sources[0]
        project.indices['0'] = media.index(src,Path(srt))
        project.touch()
        picks = montage.select(src,project.indices['0'],outline)
    else:
        picks = project.topics(0,Path(srt),theme)
    return project, [dict(p,keep=True,start=p['a'],end=p['b']) for p in picks]


def rough(project, picks, theme, progress=print, root=ROOT, outline=None):
    src = project.sources[0]
    idx = project.indices['0']
    expected = montage.select(src,idx,outline) if outline else media.recommend(src,idx,theme)
    check(len(expected)==len(picks),'选段数量有变化')
    rows = []
    for pick, original in zip(picks,expected):
        check(all(pick[k]==v for k,v in original.items()),'选段依据变化，请重新检索')
        if pick['keep']:
            a,b = pick['start'],pick['end']
            check(pick['a']<=a<=pick['hit']<b<=pick['b'],'请在候选范围内调整并保留命中点')
            if outline:
                check(b>=original['cueEnd'],'请保留完整字幕')
            rows.append(dict(source=0,a=a,b=b))
    check(rows,'请至少保留一段')
    project = deepcopy(project)
    if rows!=project.rows:
        project.replace(rows)
    project.history.clear()
    folder = root/uuid4().hex
    folder.mkdir(parents=True)
    origin = dict(theme=theme,picks=picks,method='subtitle-keywords',srt=idx['srtSha'])
    if outline:
        origin.update(method='script-subtitle-keywords',outline=outline,missing=montage.missing(outline,picks))
    progress('按脚本顺序组装、核对帧数与声音' if outline else '按原片时间顺序组装、核对帧数与声音')
    audio = project.call('export',version=project.version,target=folder/'assembly.mp4')
    if outline and src['audio']:
        progress('复听提示  /  测量粗剪切口两侧的原声电平')
        origin['joins'] = montage.check_joins(audio,rows)
    return Session.start(folder,project,origin,audio,progress)


def anchor(project, base, frame, text, end=None):
    check(type(frame) is int and (end is None or type(end) is int),'请标记有效帧')
    for i,s in enumerate(project.timeline()):
        if s['start']<=frame<s['end']:
            check(review_ops.target(text,i,project.rows)==i,'指令与播放头指向不同镜头')
            check(end is None or frame<end<=s['end'],'区间应在同一镜内，跨镜请分条标注')
            c = s['clip']
            return dict(base=base,shot=f's{i+1:02}',source=project.sources[c['source']]['sha'],
                        frame=frame,offset=frame-s['start'],sourceFrame=c['a']+frame-s['start'],
                        start=s['start'] if end is None else frame,end=s['end'] if end is None else end,
                        range=end is not None,text=text)
    raise ValueError('播放头越界')


def finish_push(project, clip, note, untouched_tail):
    """Stay inside the annotation. Two ordinary moves keep both renderers editable."""
    review = clip['review']
    if not (note['range'] and review['motion']=='push' and untouched_tail):
        return [clip], ''
    # A detected source cut can hide a reset. Never cross that cut to lengthen a move.
    index = project.indices.get(str(clip['source']), {})
    if clip['b'] in index.get('cuts', ()):
        return [clip], ''
    count = clip['b']-clip['a']
    # Preserve the 36-frame minimum for each eased move (review_ops.guard).
    if count < 72:
        return [clip], ' · 区间不足两次缓动，末尾可能回跳'
    back = max(36, round(count*.4))
    pivot = clip['b']-back
    forward = dict(clip,b=pivot)
    settle = dict(clip,a=pivot,review=dict(review,motion='pull'))
    reason = (f" · 同镜接原景，{(note['end']-back)/30:.2f} 秒起缓拉，"
              f"{note['end']/30:.2f} 秒前回到 100%")
    return [forward,settle], reason


def batch(project,base,notes,online=False,margins=None):
    check(0<len(notes)<=12,'每批请添加 1 至 12 条意见')
    groups = {}
    for note in sorted(notes,key=lambda n:n['start']):
        expected = anchor(project,base,note['frame'],note['text'],note['end'] if note['range'] else None)
        check(note==expected,'批注版本或位置已失效')
        group = groups.setdefault(note['shot'],[])
        check(not group or group[-1]['end']<=note['start'],'意见区间重叠，点批注作用于整镜，请合并或改用区间')
        group.append(note)
    margins=margins or {}
    prepared={}
    if online and len(notes)>1:
        payload=[]
        for note in notes:
            i=int(note['shot'][1:])-1
            clip=project.rows[i]
            src=project.sources[clip['source']]
            start=note['sourceFrame'] if note['range'] else clip['a']
            sample=dict(clip,a=start,b=start+note['end']-note['start'])
            stats=review_ops.sample(src,sample)
            if i in margins:
                stats=dict(stats,margin=margins[i])
            old=clip.get('review',native_review.DEFAULT)
            payload.append(dict(feedback=note['text'],metrics=stats,prior={k:old[k] for k in ('motion','zoom')}))
        decisions=review_ops.directions(payload)
        prepared={n['start']:(item['metrics'],move) for n,item,move in zip(notes,payload,decisions,strict=True)}
    rows,details = [],[]
    for i,span in enumerate(project.timeline()):
        c,at = span['clip'],span['start']
        def part(a,b):
            return dict(c,a=c['a']+a-span['start'],b=c['a']+b-span['start'])
        group = groups.get(f's{i+1:02}',[])
        for j,note in enumerate(group):
            start,end = note['start'],note['end']
            if at<start:
                rows.append(part(at,start))
            # plan on a private copy so one proposal cannot invalidate another.
            scratch = deepcopy(project)
            scratch.rows[i] = part(start,end)
            proposal,why,_ = review_ops.plan(scratch,i,note['text'],
                    c.get('review',native_review.DEFAULT)['role'],remote=online,
                    prepared=prepared.get(start),caption_margin=margins.get(i))
            result = proposal['rows'][i]
            check(result['review']['zoom']>100,f'第 {i+1} 镜无需变化或保护规则禁止放大，请调整意见')
            next_start = group[j+1]['start'] if j+1<len(group) else span['end']
            moves,reason = finish_push(project,result,note,end<next_start)
            rows.extend(moves)
            summary,separator,metrics = why.partition('\n')
            details.append(f'{start/30:g}–{end/30:g} 秒  '+summary+reason+separator+metrics)
            at = end
        if at<span['end']:
            rows.append(part(at,span['end']))
    valid(rows,project.sources)
    return rows,details


class Session:
    @classmethod
    def start(cls,folder,project,origin,audio,progress):
        self = cls()
        self.folder,self.project = folder,project
        project.save(folder/'A.jjcut')
        a = review_render.render(folder,project,audio,folder/'A.mp4',progress)
        a.update(cut=project.stamp,name='A')
        self.data = dict(format='studio-1',origin=origin,A=a,selected='A',notes=[],
                         frames=project.timeline()[-1]['end'],base=wf.key([origin,a]))
        self.stamp = None
        self.save()
        return self

    @classmethod
    def open(cls,folder):
        self = cls()
        check(not str(folder).startswith('\\\\'),'仅支持本机会话')
        self.folder = Path(folder).resolve()
        check((self.folder/'session.json').stat().st_size<1024*1024,'会话记录过大')
        self.stamp = media.digest(self.folder/'session.json')
        self.data = wf.read(self.folder/'session.json')
        d = self.data
        check(d['format']=='studio-1' and d['base']==wf.key([d['origin'],d['A']]),'审片记录损坏')
        check(d['selected'] in ('A','B') and d['selected'] in d,'选定版本不存在')
        self.project = Project.open(self.folder/'A.jjcut')
        check(self.project.timeline()[-1]['end']==d['frames'],'会话时长变化')
        for side in ('A','B'):
            if side in d:
                self.verify(side)
        self.check_disk()
        return self

    def check_disk(self):
        record = self.folder/'session.json'
        check((self.stamp is None and not record.exists()) or
              (self.stamp and media.digest(record)==self.stamp),'会话被其他窗口修改，请重新打开')

    def save(self,**changes):
        with wf.exclusive(self.folder):
            self.check_disk()
            record = self.folder/'session.json'
            wf.atomic(record,dict(self.data,**changes))
            self.data.update(changes)
            self.stamp = media.digest(record)

    def path(self,side,ext='.mp4'):
        check(side in ('A','B') and side in self.data,'尚无该版本')
        name = self.data[side]['name']
        check(name=='A' if side=='A' else name.startswith('B-') and len(name)==34 and
              all(c in '0123456789abcdef' for c in name[2:]),'无效版本路径')
        return self.folder/(name+ext)

    def verify(self,side):
        check(media.digest(self.path(side))==self.data[side]['sha'] and
              media.digest(self.path(side,'.jjcut'))==self.data[side]['cut'],'版本文件发生变化')
        if side=='B':
            check(self.data[side]['base']==self.data['base'],'返片基线不符')

    def select(self,side):
        self.verify(side)
        self.save(selected=side)

    def add(self,frame,text,end=None):
        check(self.data['selected']=='A','请在 A 版标注，新一批从 A 重新制作')
        note = anchor(self.project,self.data['base'],frame,text,end)
        self.save(notes=self.data['notes']+[note])

    def plan(self,online=False):
        self.pending = None
        self.check_disk()
        self.verify('A')
        check(self.data['selected']=='A','请切回 A 版')
        p = deepcopy(self.project)
        notes = self.data['notes']
        from . import idea,rail
        origin=self.data['origin']
        draft=origin.get('idea',{})
        # Only our own output has known caption bounds. Other footage retains edge detection.
        margins={}
        if draft and origin.get('approval')==wf.key(draft):
            margins={i:rail.CAPTION_MARGIN for i,shot in enumerate(draft['shots']) if shot['scene'] in idea.RAIL}
        rows,details = batch(p,self.data['base'],notes,online,margins)
        ticket = p.propose(rows)
        self.pending = (self.stamp,p,ticket,details,online)
        return details

    def confirm(self,progress=print):
        stamp,p,ticket,details,online = self.pending
        self.check_disk()
        check(self.stamp==stamp,'意见已改变，请重新核对')
        self.verify('A')
        p.call('confirm',version=ticket['version'],token=ticket['token'])
        name = 'B-'+uuid4().hex
        p.save(self.folder/(name+'.jjcut'))
        b = review_render.render(self.folder,p,self.path('A'),self.folder/(name+'.mp4'),progress)
        self.verify('A')
        b.update(name=name,base=self.data['base'],cut=p.stamp,notes=self.data['notes'],
                 details=details,planner='DeepSeek' if online else 'rules')
        self.save(B=b,notes=[],selected='B')

    def export(self,target):
        side = self.data['selected']
        self.check_disk()
        self.verify(side)
        return review_render.deliver(self.path(side),target,self.data[side]['sha'],self.data['frames'])

    def handoff(self):
        self.verify('B')
        p = Project.open(self.path('B','.jjcut'))
        return native_review.prepare(self.folder,p.sources,p.rows,add_menu=False)
