"""Local MCP stdio service. Tools accept no code, file paths or project names."""
import json
import sys
from . import resolve_link as link

VERSIONS=('2025-06-18','2025-03-26','2024-11-05')
DESCRIPTIONS={
    'resolve_status':'读取当前绑定的镜间工程、时间线、播放头和版本。',
    'audit_pair':'只读检查单视频单音频的切点、源入点和启用状态，不代替五视频三音频分轨验收。',
    'audit_tracks':'核对分层示例五条视频和三条音频的启用状态、切点、源入点与首尾。',
    'list_shots':'读 V1 镜头的半开帧区间和运镜标记，标记不证明实际画面效果。',
    'render_status':'读取渲染状态、作业数量和末项进度。不会启动渲染。',
    'focus_shot':'移动已绑定 B_Review 播放头到有标记的指定镜头，回读时间码。',
    'disconnect':'停止当前镜间连接，保留工程和菜单。',
    'inspect_example':'仅检查随附的离线 OTIO 摘要，不能用于判定实时连接。'}
PROMPTS={
    'preflight':('分层审片前检查','调用 resolve_status、audit_tracks、list_shots。注明工程名、时间线与帧数，逐项报告异常和缺失证据。不要修改时间线。'),
    'locate':('定位审片反馈','先读 list_shots。用户明确指定镜头和位置后，调用 focus_shot，核对回执帧是否在镜头范围内并给出实际时间码。没有有效标记就停止。'),
    'delivery':('渲染复核','调用 resolve_status 和 render_status。区分渲染中、失败、完成和缺少作业记录。需要另行验收导出文件，不能用空队列推断完成。')}
LAYERS={'video':['scene.mp4','actor.mov','title.mov','En.mov','Zh.mov'],
        'audio':['voice.wav','music.wav','sfx.wav']}


def schema(name):
    fields={}
    if name=='focus_shot':
        fields={'shot':{'type':'integer','minimum':1,'maximum':64},
                'anchor':{'type':'string','enum':list(link.ANCHORS)}}
    return {'name':name,'description':DESCRIPTIONS[name],
            'inputSchema':{'type':'object','properties':fields,'required':list(fields),'additionalProperties':False},
            'annotations':{'readOnlyHint':name not in ('focus_shot','disconnect'),
                           'destructiveHint':False,'openWorldHint':False}}


def audit(info):
    issues=[]
    ref=None
    tracks=info.get('tracks') or []
    if info.get('fps')!=30 or info.get('frames',0)<=0:issues.append('帧率或时长异常')
    for kind,names in LAYERS.items():
        group=[t for t in tracks if t['kind']==kind]
        if len(group)!=len(names) or info.get(kind)!=len(names):issues.append(kind+' 轨道数异常')
        for i,name in enumerate(names,1):
            key=kind[0].upper()+str(i)
            matches=[t for t in group if t['index']==i]
            if len(matches)!=1:
                issues.append(key+' 缺失或重复')
                continue
            track=matches[0]
            if track.get('name')!=name:issues.append(key+' 轨名不符合模板 '+name)
            if track.get('enabled') is not True:issues.append(key+' 未确认启用')
            cuts=[]
            end=0
            for j,c in enumerate(track.get('items') or [],1):
                a,b=c['a'],c['b']
                pos=f'{key} S{j}'
                if a!=end or b<=a:issues.append(pos+' 断档或重叠')
                if c.get('enabled') is not True:issues.append(pos+' 未确认启用')
                if c.get('source')!=a:issues.append(pos+' 源入点偏移或未知')
                cuts.append((a,b))
                end=b
            if not cuts or end!=info['frames']:issues.append(key+' 时长不符')
            if key=='V1':ref=cuts
            elif cuts!=ref:issues.append(key+' 切点与 V1 不符')
    return {'passed':not issues,'issues':issues,'segments':len(ref or []),
            'checked':sum(len(t.get('items') or []) for t in tracks)}


def audit_pair(info):
    """V1/A1 may be re-ordered: compare to each other, not to record time."""
    issues=[]
    tracks=info.get('tracks') or []
    if info.get('fps')!=30 or info.get('frames',0)<=0:
        issues.append('帧率或时长异常')
    if len(tracks)!=2 or info.get('video')!=1 or info.get('audio')!=1:
        issues.append('此项仅用于单视频单音频的镜间返片')
    cuts=[]
    for kind,key in [('video','V1'),('audio','A1')]:
        found=[t for t in tracks if t['kind']==kind and t['index']==1]
        row=[]
        if len(found)!=1 or found[0].get('enabled') is not True:
            issues.append(key+' 缺失、重复或停用')
        else:
            end=0
            for i,c in enumerate(found[0]['items'],1):
                a,b,src=c['a'],c['b'],c.get('source')
                if a!=end or b<=a or type(src)!=int or src<0 or c.get('enabled') is not True:
                    issues.append(f'{key} 第 {i} 段有空隙、重叠、停用或源入点异常')
                row.append((a,b,src))
                end=b
            if not row or end!=info['frames']:
                issues.append(key+' 首尾未覆盖全片')
        cuts.append(row)
    if cuts[0]!=cuts[1]:
        issues.append('V1 与 A1 切点或源入点不一致')
    return dict(scope='V1/A1',passed=not issues,issues=issues,segments=len(cuts[0]),
                checked=sum(map(len,cuts)))


def execute(name,args):
    if not isinstance(name,str) or name not in DESCRIPTIONS:raise ValueError('未开放此工具')
    if not isinstance(args,dict) or set(args)!=set(schema(name)['inputSchema']['required']):
        raise ValueError('参数不匹配')
    if name=='inspect_example':
        base=link.BASE.parent if getattr(sys,'frozen',False) else link.BASE
        info=json.loads((base/'resolve/sample.json').read_bytes())
        info['mode']='offline'
    else:
        info=link.request('audit_tracks' if name=='audit_pair' else name,**args)
        info['mode']='live'
    if name in ('inspect_example','audit_tracks'):info['audit']=audit(info)
    if name=='audit_pair':info['audit']=audit_pair(info)
    if name=='render_status' and info.get('jobs')=={}:info['jobs']=[]
    if name=='list_shots' and info.get('shots')=={}:info['shots']=[]
    return info


class Server:
    def __init__(self):
        self.state='new'

    def dispatch(self,msg):
        def error(code,text):
            return dict(jsonrpc='2.0',id=key,error=dict(code=code,message=text))
        key=None
        if not isinstance(msg,dict) or msg.get('jsonrpc')!='2.0' or not isinstance(msg.get('method'),str):
            return error(-32600,'Invalid Request')
        method=msg['method']
        if 'id' not in msg:
            if method=='notifications/initialized' and self.state=='init':self.state='ready'
            return None
        if type(msg['id']) not in (int,str):return error(-32600,'Invalid id')
        key=msg['id']
        p=msg.get('params',{})
        if not isinstance(p,dict):return error(-32602,'Invalid params')
        if method=='initialize' and self.state=='new':
            v=p.get('protocolVersion')
            if not isinstance(v,str):return error(-32602,'Missing protocol version')
            self.state='init'
            result={'protocolVersion':v if v in VERSIONS else VERSIONS[0],
                    'serverInfo':{'name':'jingjian-resolve','version':'0.4.0'},
                    'capabilities':{'tools':{},'prompts':{}}}
        elif method=='ping':result={}
        elif self.state!='ready':return error(-32002,'Initialize first')
        elif method=='tools/list':result={'tools':[schema(n) for n in DESCRIPTIONS]}
        elif method=='prompts/list':
            result={'prompts':[dict(name=n,description=v[0]) for n,v in PROMPTS.items()]}
        elif method=='prompts/get':
            n=p.get('name')
            if not isinstance(n,str) or n not in PROMPTS or p.get('arguments'):return error(-32602,'Invalid prompt')
            title,instruction=PROMPTS[n]
            result={'description':title,'messages':[{'role':'user','content':{'type':'text','text':instruction}}]}
        elif method=='tools/call':
            try:
                value=execute(p.get('name'),p.get('arguments',{}))
                data=json.dumps(value,ensure_ascii=False,allow_nan=False)
                failed=False
            except (OSError,ValueError,KeyError,TypeError) as e:
                data=str(e) if isinstance(e,ValueError) else '本机文件或回执异常，请检查安装与连接'
                failed=True
            result={'isError':failed,'content':[{'type':'text','text':data}]}
        else:return error(-32601,'Method not found')
        return dict(jsonrpc='2.0',id=key,result=result)


def serve():
    server=Server()
    stream=sys.stdin.buffer
    while True:
        line=stream.readline(65537)
        if not line:return
        if len(line)>65536:return
        try:out=server.dispatch(json.loads(line.decode('utf8')))
        except (UnicodeError,ValueError,RecursionError):
            out=dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message='Parse error'))
        except Exception:
            out=dict(jsonrpc='2.0',id=None,error=dict(code=-32603,message='Internal error'))
        if out is not None:
            sys.stdout.buffer.write(json.dumps(out,ensure_ascii=False).encode('utf8')+b'\n')
            sys.stdout.buffer.flush()


if __name__=='__main__':serve()
