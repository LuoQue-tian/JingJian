"""F1 deterministic read-only planning. No task execution, remote clients or media writes."""
import copy, re, threading
from pathlib import Path
from . import shelf, voiceflow as wf

ROOT=wf.HOME/'plan-work'
FORMAT='p2-plan-1'
SCOPE='internal-preview'
MODEL='voice.kokoro@1'
TOOLS={
 'brief':('brief.validate','交付规格','补齐输入并复核授权'),
 'script':('script.check','英文台词与小字中文','改写本句后重新预检'),
 'voice':('voiceflow.kokoro','逐句人声及采样时标','检查离线模型和发音，超时改写，禁止截尾'),
 'score':('local.score','本地配乐分轨','更换本地配乐方案并复核节拍'),
 'caption':('episode.subtitles','逐句字幕时标','核对口播起止采样后重排字幕'),
 'board':('storyboard.layout','镜头构图','检查画幅和锁定素材，修改本镜'),
 'motion':('local.motion','无字动效片段','从本镜构图恢复并核对首尾帧'),
 'fx':('local.accent','逐镜音效','核对音效摘要和镜内落点'),
 'mix':('local.mix','人声、配乐、音效及混音','保留分轨，复核峰值和人声音量'),
 'subtitles':('episode.subtitles','双语 SRT 与 ASS','检查时间顺序和字幕安全区'),
 'assembly':('ffmpeg.mux','内部审片 MP4','复用分轨和镜头，重新封装'),
 'review':('local.review','技术检查与人工审片单','技术失败退回对应节点，审美项留待人工判断'),
 'handoff':('resolve.package','时间线、分轨、素材和版本清单','校验路径与帧率，保留原工程')}
# Prices come from local policy, never from the brief. No provider is invoked.
RATES={tool:0 for tool,_,_ in TOOLS.values()}
def catalog():
    return {k:dict(title=v['title'],kind=v['kind'],version=wf.key(v))
            for k,v in wf.read(shelf.ROOT/'catalog.json').items() if v['scope']==SCOPE}

def examples():
    return wf.read(wf.HOME/'briefs.json')

def order(nodes):
    by={n['id']:n for n in nodes}
    if len(by)!=len(nodes):raise ValueError('重复节点')
    done={}
    while len(done)<len(nodes):
        count=len(done)
        for key,n in by.items():
            if key in done:continue
            if any(d not in by for d in n['deps']):raise ValueError('依赖节点缺失')
            if all(d in done for d in n['deps']):
                done[key]=wf.key([n['tool'],n['input'],n['output'],[done[d] for d in n['deps']]])
        if count==len(done):raise ValueError('任务图存在循环依赖')
    return [dict(by[k],key=v) for k,v in done.items()]

def cost(nodes,rates):
    prices=[rates.get(n['tool']) for n in nodes]
    if any(type(v)!=int or v<0 for v in prices):return None
    return sum(prices)

def change(old,new):
    a={n['id']:n['key'] for n in old['nodes']}
    b={n['id']:n['key'] for n in new['nodes']}
    return dict(affected=[k for k in b if a.get(k)!=b[k]],removed=[k for k in a if k not in b],
                same=[k for k in b if a.get(k)==b[k]])

def compile_plan(brief,expected=None):
    b=copy.deepcopy(brief)
    if not isinstance(b,dict):raise ValueError('选题必须为对象')
    errors=[]
    def fail(code,field,msg):errors.append(dict(code=code,field=field,message=msg))
    def text(obj,k,prefix='',limit=120):
        v=obj.get(k)
        if not isinstance(v,str) or not v.strip() or len(v)>limit or not v.isprintable():
            fail('input',prefix+k,f'请填写 1–{limit} 字单行内容')
    for k in ('topic','audience','music'):text(b,k)
    for k,v in [('language','en'),('voice',MODEL),('aspect','9:16')]:
        if b.get(k)!=v:fail('profile',k,'当前支持 '+v)
    for k,v in [('scope',SCOPE),('target','local-review')]:
        if b.get(k)!=v:fail('permission',k,'仅允许本机内部审片')
    for k in b.keys()-{'topic','audience','music','language','voice','aspect','duration','budgetFen','scope','target','shots'}:
        fail('input',k,'未知字段，不能从选题覆盖执行策略')
    seconds=b.get('duration')
    if type(seconds)!=int or not 1<=seconds<=180:fail('input','duration','总时长须为 1–180 整秒')
    cap=b.get('budgetFen')
    if type(cap)!=int or not 0<=cap<=10000000:fail('budget','budgetFen','费用上限必须是非负整数分')
    shots=b.get('shots')
    if not isinstance(shots,list) or not 1<=len(shots)<=24:
        fail('input','shots','请提供 1–24 个镜头')
        shots=[]
    ids=set()
    total=0
    used={MODEL}
    items=catalog()
    for i,s in enumerate(shots):
        prefix='shots.'+str(i)+'.'
        if not isinstance(s,dict):
            fail('input',prefix,'无效镜头')
            continue
        if s.keys()-{'id','seconds','en','zh','direction','asset','fx'}:fail('input',prefix,'未知镜头字段')
        k=s.get('id')
        if not isinstance(k,str) or not re.fullmatch('[a-z][a-z0-9-]{0,25}',k) or k in ids:
            fail('input',prefix+'id','镜头 ID 缺失、重复或格式错误')
        else:ids.add(k)
        duration=s.get('seconds')
        if type(duration)!=int or not 1<=duration<=180:fail('input',prefix+'seconds','镜长须为正整数秒')
        else:total+=duration
        for field,limit in [('en',250),('zh',45),('direction',180)]:text(s,field,prefix,limit)
        for field,kinds in [('asset',('character','scene','texture','prop','part')),('fx',('sfx',))]:
            asset=s.get(field)
            if not isinstance(asset,str) or items.get(asset,{}).get('kind') not in kinds:
                fail('asset',prefix+field,'缺少已授权素材或素材类别错误')
            else:used.add(asset)
    if seconds!=total:fail('timing','duration',f'镜头合计 {total} 秒，与总时长不一致')
    def blocked():return dict(format=FORMAT,brief=b,ready=False,errors=errors,nodes=[])
    if errors:return blocked()
    try:
        lock=shelf.select(sorted(used))
        shelf.resolve(lock)
        records=wf.read(shelf.ROOT/'catalog.json')
        if any(wf.key(records[k])!=h for k,h in lock.items()):raise ValueError('预检期间素材发生变化')
    except (OSError,ValueError,KeyError,TypeError) as exc:
        fail('asset','lock','素材或依赖校验失败 · '+str(exc)[:100])
        return blocked()
    if expected is not None and lock!=expected:
        fail('version','lock','版本或依赖已改变，请核对后重新规划')
        return blocked()
    try:engine=wf.key(wf.engine('kokoro'))
    except (OSError,ValueError,KeyError):
        fail('engine','voice','未找到完整的本地 Kokoro 模型')
        return blocked()
    def versions(item):
        subset={item:lock[item]}
        for child in records[item]['recipe'].get('depends',[]):subset.update(versions(child))
        return subset
    nodes=[]
    def add(kind,deps,params,shot=''):
        tool,output,recovery=TOOLS[kind]
        key=kind+('/'+shot if shot else '')
        nodes.append(dict(id=key,kind=kind,deps=deps,tool=tool,input=params,output=output,recovery=recovery))
        return key
    root=add('brief',[],{k:b[k] for k in ['topic','audience','language','scope','target']})
    score=add('score',[root],dict(mood=b['music'],seconds=seconds))
    voices=[];captions=[];clips=[];effects=[]
    for s in shots:
        k=s['id']
        frames=s['seconds']*30
        script=add('script',[root],dict(en=s['en'],frames=frames),k)
        voice=add('voice',[script],dict(voice=MODEL,profile=lock[MODEL],engine=engine,rate=48000),k)
        voices.append(voice)
        captions.append(add('caption',[voice],dict(zh=s['zh']),k))
        art=s['asset']
        board=add('board',[script],dict(direction=s['direction'],aspect=b['aspect'],asset=art,
                  versions=versions(art)),k)
        clips.append(add('motion',[board,voice],dict(fps=30,frames=frames),k))
        fx=s['fx']
        effects.append(add('fx',[voice],dict(asset=fx,versions=versions(fx),at='shot-start'),k))
    mix=add('mix',[score,*voices,*effects],dict(samples=seconds*48000))
    titles=add('subtitles',captions,dict(primary='en',secondary='zh-small'))
    film=add('assembly',[*clips,mix,titles],dict(frames=seconds*30,size=[1080,1920]))
    review=add('review',[film],dict(technical=True,human=True))
    add('handoff',[review,mix,titles,*clips],dict(openResolve=False,scope=SCOPE))
    try:nodes=order(nodes)
    except ValueError as exc:
        fail('graph','nodes',str(exc))
        return blocked()
    price=cost(nodes,RATES)
    if price is None:fail('unknown-price','tools','缺少可靠报价，禁止按零费用通过')
    elif price>cap:fail('budget','budgetFen',f'预计 {price} 分，超过上限 {cap} 分')
    if errors:return blocked()
    body=dict(format=FORMAT,brief=b,lock=lock,nodes=nodes,estimatedFen=price,externalCalls=0,
              priceSource='local-only-v1',ready=True,errors=[])
    return dict(body,id=wf.key(body))

class Plans:
    def __init__(self,root=ROOT):
        self.root=Path(root)
        self.writer=threading.Lock()
    def list(self):
        return sorted([p.stem for p in self.root.glob('*.json') if re.fullmatch('[0-9a-f]{64}',p.stem)])
    def read(self,key):
        if not isinstance(key,str) or not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('无效计划编号')
        p=self.root/(key+'.json')
        if not p.resolve().is_relative_to(self.root.resolve()):raise ValueError('错误路径')
        saved=wf.read(p)
        if saved.get('id')!=key or wf.key({k:v for k,v in saved.items() if k!='id'})!=key:
            raise ValueError('计划摘要不匹配')
        return saved
    def reopen(self,key):
        saved=self.read(key)
        live=compile_plan(saved['brief'],saved['lock'])
        if live.get('id')!=key:
            if live['ready']:raise ValueError('任务或工具版本已变化，请重新预检')
            raise ValueError(live['errors'][0]['message'])
        return live
    def save(self,b,plan_id):
        p=compile_plan(b)
        if not p['ready'] or p['id']!=plan_id:raise ValueError('预检失败或输入已变，请重新规划')
        with self.writer:
            self.root.mkdir(exist_ok=True,parents=True)
            if (self.root/(plan_id+'.json')).exists():return self.reopen(plan_id)
            wf.atomic(self.root/(plan_id+'.json'),p)
        return p

