"""F3 case files. Only read pinned F2 handoffs. No execution or publication permissions."""
import argparse,copy,hashlib,json,re,zipfile
from pathlib import Path
from . import executor as ex, planner as pl, voiceflow as wf
from .executor import check

ROOT=wf.HOME/'role-work'
RELEASE=ex.ROOT/'verification'/'release'
FINAL=RELEASE/'final'
SKILL=wf.HOME.parent/'skills/shot-style-review/SKILL.md'
PINS={'Resilient':'88033facd33744489c5d19c38cac3d65a7c265905714e4c17265c59dc830fabc',
      'Intermittent':'b7dd6d541e3c1e8f46a3697ea156d49c1de37311b16a536776767629f076de93'}
ROLES={'director':{'intent'},'executor':{'capability'},'technical':{'inspect','locate'},
       'reviewer':{'compare'},'curator':{'review-skill'}}
AXES={
 'composition':('构图','主体是否容易找到，读完字幕后能否自然回到单词？','上移后主体或装饰可能碰到页眉。'),
 'palette':('配色','哪一侧的词形更清楚，同时保留背景层次？','冷色字可能在偏蓝背景上失去对比。'),
 'motion':('运动','单词出现时，哪一侧更容易连续读出完整拼写？','非线性曲线的中段可能过快，末尾字母可能被忽略。'),
 'transition':('衔接','从完整单词进入词根时，哪一侧更容易保持视线？','交叠可能造成重影，让词根更难读。')}
SKILL_PIN='a833dc2f1e55a121fccac83b16164b1808812a9763d10adbe43a0b555f60af5b'
def source(topic):
    check(topic in PINS,'未知交付')
    path=FINAL/(topic+'.zip')
    check(wf.digest(path)==PINS[topic],'交接包版本变更，停止派发')
    with zipfile.ZipFile(path) as z:
        def read(k):return json.loads(z.read(topic+'/'+k).decode('utf8'))
        p=read('plan.json')
        check(p==pl.Plans(ex.FIXTURES).read(ex.ORIGINAL[topic]),'计划错版')
        receipt=read('receipt.json')
        check(set(z.namelist())=={topic+'/'+x for x in [*receipt['files'],'receipt.json','plan.json']},'交付清单不一致')
        timings=read('timings.json')
    return dict(topic=topic,package=PINS[topic],plan=p,receipt=receipt,timings=timings)

def downstream(case,targets):
    found=set(targets);result=[]
    for n in case['plan']['nodes']:
        if n['id'] in found or any(k in found for k in n['deps']):
            found.add(n['id']);result.append(n['id'])
    check(set(targets)<=set(result),'未定义的节点')
    return result

def span(case,shot):
    start=0
    for s in case['plan']['brief']['shots']:
        end=start+s['seconds']*30
        if s['id']==shot:return dict(shot=shot,start=start,endExclusive=end)
        start=end
    raise ValueError('镜头不在当前快照中')

def audit(case,folder=None):
    folder=Path(folder or FINAL/case['topic'])
    check(folder.is_dir(),'交付目录不可用')
    errors=[]
    files=case['receipt']['files']
    def record(file,observed,targets,shot=None,reason='digest'):
        errors.append(dict(file=file,expected=files[file],observed=observed,reason=reason,targets=targets,
                           impacted=downstream(case,targets),evidence=span(case,shot) if shot else None))
    for file,expected in files.items():
        path=folder/file
        inside=path.resolve().is_relative_to(folder.resolve())
        observed=wf.digest(path) if inside and path.is_file() else None
        if observed==expected:continue
        clip=re.fullmatch(r'\d\d-([a-z]+)\.mp4',file)
        if clip:
            k=clip[1];record(file,observed,['motion/'+k],k)
        elif file.endswith('.srt') and observed:
            # Use the trusted captions, not timestamps from a damaged copy.
            with zipfile.ZipFile(FINAL/(case['topic']+'.zip')) as z:
                ref=z.read(case['topic']+'/'+file).decode('utf-8-sig').replace('\r\n','\n').strip().split('\n\n')
            alt=path.read_text('utf-8-sig',errors='replace').strip().split('\n\n')
            if len(alt)==len(ref) and alt!=ref:
                for cue,a,b in zip(case['timings'],ref,alt,strict=True):
                    if a!=b:record(file,observed,['caption/'+cue['id']],cue['id'],'cue-mismatch')
            else:record(file,observed,['subtitles'])
        else:
            target={'music.wav':'score','mix.wav':'mix','voice.wav':'mix','sfx.wav':'mix','Bilingual.ass':'subtitles',
                    'timings.json':'subtitles','English.srt':'subtitles','Chinese.srt':'subtitles',
                    'review.json':'review','sheet.jpg':'review',case['topic']+'.mp4':'assembly'}.get(file,'handoff')
            record(file,observed,[target])
    return dict(role='technical',package=case['package'],plan=case['plan']['id'],passed=not errors,
        checked=len(files),issues=errors,policy='先核对交付副本与回执，再决定是否重建。定位仅为建议。')

def capability(case,need):
    # The live policy does not accept authority, budget, account or price from the caller.
    rules={
      'check-package':('shared','本机 ZIP 与 SHA-256 核验',[], '交接包摘要一致后复查'),
      'trace-shot':('shared','F1 依赖图与 F2 逐句时标',[],'需要有效的计划和镜头 ID'),
      'preview':('topic','F2 本机适配器',[],'仅适用于已锁定的两题。需在 F2 单独启动制作。'),
      'new-topic':('missing','脚本校对、离线发音与镜头适配',['选题专用发音','分镜实现','新题验收证据'],'补齐本地适配器和新题预检后复测'),
      'dsh':('external','DSH · deepseek-account',['本次调用授权','账户可用证据','可核实报价'],'必须逐项核实。禁止切换到 API Key 或其他模型。'),
      'resolve-import':('manual','达芬奇空白工程导入',['独立测试工程','导入授权','重连与帧率核验记录'],'仅在独立工程核对 4 个镜头及 3 轨声音'),
      'listen':('manual','人工英语听审',['发音、重音及混音听审记录'],'人工记录原句、帧号和听感'),
      'blind':('manual','本机随机左右对照页',['经独立核实的真人盲评','反例与复测结论'],'核对来源和版本，不足时保留候选')}
    check(need in rules,'不支持的能力，禁止回退到其他工具')
    scope,tool,missing,resume=rules[need]
    if need=='preview':
        try:
            p=pl.Plans(ex.FIXTURES).reopen(case['plan']['id'])
            ex.preflight(p)
        except (ValueError,OSError,KeyError) as err:
            missing=[str(err)[:180]]
    return dict(need=need,scope=scope,tool=tool,missing=missing,resume=resume,
                status='blocked' if missing else 'available',budgetFen=0,
                priceFen=None if scope in ('external','missing','manual') else 0,
                priceSource='未核实' if scope in ('external','missing','manual') else 'F1 local-only-v1',
                account='unverified' if scope=='external' else None,fallback=False)

def route(case,req,folder=None):
    check(isinstance(req,dict),'无效角色请求')
    role=req.get('role');op=req.get('action')
    check(role in ROLES and op in ROLES[role],'角色越权或未知操作')
    extra={'intent':{'shot'},'locate':{'shot','frame','kind'},'capability':{'need'},
           'compare':{'axis','shot'},'inspect':set(),'review-skill':set()}[op]
    check(set(req)=={'role','action','plan','package'}|extra,'缺少字段或试图覆盖执行策略')
    check(req['package']==case['package'] and req['plan']==case['plan']['id'],'目标版本不一致')
    out=dict(request=req,role=role,action=op,topic=case['topic'],executed=False,changesDefault=False)
    if op=='inspect':return dict(out,result=audit(case,folder))
    if op=='capability':return dict(out,result=capability(case,req['need']))
    if op=='review-skill':
        check(wf.digest(SKILL)==SKILL_PIN,'技能版本变化')
        return dict(out,result=dict(status='candidate-only',skill=SKILL_PIN,requires=['真人盲评','反例审阅','跨题复测','人工批准']))
    k=req['shot']
    area=span(case,k)
    s=next(x for x in case['plan']['brief']['shots'] if x['id']==k)
    out['evidence']=dict(area,plan=case['plan']['id'],package=case['package'])
    if op=='intent':
        return dict(out,result=dict(line=s['en'],direction=s['direction'],focus=s['asset'],sound=s['fx'],
                versions={key:case['plan']['lock'][key] for key in (s['asset'],s['fx'])}))
    if op=='compare':
        axis=req['axis']
        check(axis in AXES and k=='reveal','尚无该单变量对照')
        check(audit(case,folder)['passed'],'先排除技术故障')
        return dict(out,result=dict(status='retain-both',axis=axis,question=AXES[axis][1],risk=AXES[axis][2],
                 nextShot='roots' if axis=='transition' else None))
    frame=req['frame']
    check(type(frame)==int and area['start']<=frame<area['endExclusive'],'帧不在该镜头范围')
    check(req['kind'] in {'caption','motion','voice','fx','board'},'技术故障类别未知')
    target=req['kind']+'/'+k
    out['evidence'].update(frame=frame,localFrame=frame-area['start'])
    return dict(out,result=dict(status='proposed',target=target,impacted=downstream(case,[target]),
                     recovery=next(n['recovery'] for n in case['plan']['nodes'] if n['id']==target)))

def request(case,role,action,**fields):
    return dict(role=role,action=action,package=case['package'],plan=case['plan']['id'],**fields)

def dossier(case):
    def ask(role,op,**kw):return route(case,request(case,role,op,**kw))
    quality=ask('technical','inspect')
    return dict(topic=case['topic'],package=case['package'],plan=case['plan']['id'],quality=quality,
        intent=[ask('director','intent',shot=s['id']) for s in case['plan']['brief']['shots']],
        dispatch=[ask('executor','capability',need=n) for n in ('check-package','trace-shot','preview','new-topic','dsh','resolve-import','listen','blind')],
        candidates=[ask('reviewer','compare',axis=k,shot='reveal') for k in AXES] if quality['result']['passed'] else [],
        skill=ask('curator','review-skill'))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('topic',choices=PINS)
    parser.add_argument('--request',type=Path)
    a=parser.parse_args()
    case=source(a.topic)
    print(wf.encode(route(case,wf.read(a.request)) if a.request else dossier(case)))

