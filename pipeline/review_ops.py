"""Local, nondestructive direction. Only numbers and bounded text cross the optional model boundary."""
import copy
import re
from statistics import mean
from . import cut_media as media, deepseek_text as llm
from .native_review import DEFAULT, validate
from .desk_core import check

LABEL={'still':'原构图','focus':'固定近景','push':'缓推','pull':'缓拉'}
SYSTEM="""根据一镜的反馈和抽样指标规划达芬奇运镜。仅输出 JSON，字段 motion 为 still/push/pull/focus 或 clarify，
zoom 为整数，still 取100，其他运镜取101至115，reason 为不超过48字的单行中文理由。
clarify 时 zoom 取100。遇到歧义或运镜以外的请求应 clarify。不得声称看过视频或已执行修改。"""


def target(text,i,rows):
    check(type(text) is str and text.isprintable() and 0<len(text.strip())<=160,'请输入 1–160 字反馈')
    llm.no_secret(text)
    nums=re.findall(r'第([0-9一二三四五六七八九]+)(?:个)?(?:镜|段)',text)
    check(len(nums)<2 and len(nums)==text.count('第'),'请一次指定一镜，例如第12镜')
    if nums:
        n=nums[0]
        check(n.isdigit() or len(n)==1,'请用数字标明镜头')
        i=int(n)-1 if n.isdigit() else '一二三四五六七八九'.index(n)
    check(0<=i<len(rows),'没有这一镜')
    return i


def sample(src,c):
    media.verify(src)
    a,b=c['a'],c['b']
    check(b-a<=600,'请先切出 20 秒内的小片段再诊断')
    # Three independent seeks, avoiding decoding the full source or storing pixels.
    samples=[]
    bands=[]
    for n in [a,(a+b-1)//2,b-1]:
        pixels=media.run('ffmpeg','-v','error','-nostdin',*media.seek(src,n),'-frames:v','1',
                         '-vf','scale=256:256,format=gray','-f','rawvideo','pipe:1',timeout=20).stdout
        check(len(pixels)==65536,'抽帧失败，请检查片尾')
        # Narrow contrasting lines near the top or bottom can be lost in a 64px proxy.
        for y in (*range(16),*range(240,256)):
            line=pixels[y*256:(y+1)*256]
            if sum(abs(x-z)>=10 for x,z in zip(line[48:208],line[47:207]))>=28:
                bands.append(min(y,255-y))
        samples.append(bytes(pixels[y*256+x] for y in range(2,256,4) for x in range(2,256,4)))
    lights=[round(mean(f)) for f in samples]
    delta=max(round(mean(abs(x-y) for x,y in zip(f,g))) for f,g in zip(samples,samples[1:]))
    border=max(round(mean(abs(f[j]-f[j-1]) for j in range(1,4096)
                          if j%64 in (1,2,3,61,62,63) or (j%64 and j//64 in (0,1,2,61,62,63)))) for f in samples)
    return dict(frames=b-a,brightness=lights,change=delta,edge=border,margin=min(bands,default=128))


def local(text,prior,stats):
    if re.search('删除|裁剪|换脸|生成|配音|换人|字幕|调色|旋转|剪掉|音乐|转场',text):
        raise ValueError('本栏支持构图与运镜。剪切请到「剪辑指令」，其他修改暂需在达芬奇内完成。')
    if re.search('不要动|别动|恢复原构图|保持静止|取消运镜|不要推|不要拉',text):
        return 'still',100,'保留源画面'
    check(not re.search('不要|不想|别|禁止|不用',text),'请单独说明要保留的运镜')
    choices=[('push',110,'太远|推近|推进|靠近|拉近|放大|更亲近'),
             ('pull',108,'拉远|后退|拉开|展开环境|退远|收尾'),
             ('focus',105,'近景|收紧|特写')]
    selected=[(m,z) for m,z,pat in choices if re.search(pat,text)]
    check(len(selected)<=1,'包含多种运镜，请分别给每镜提意见')
    if selected:
        m,z=selected[0]
        return m,z,'五次缓入缓出' if m!='focus' else '固定构图，避免多余运动'
    if re.search('太快|太猛|幅度小|慢一点|太晃|太近',text):
        z=100+(prior['zoom']-100)//2
        return prior['motion'] if z>100 else 'still',z,'减少已有运镜幅度，保留原声和片长'
    check(re.search('自动|编导|呆板|平淡|生硬|僵硬|层次|优化',text),'试试「慢慢推近」「收尾拉远」「保持静止」或点模型提案')
    if stats['change']>=24 or stats['frames']<36:
        return 'still',100,'画面变化大或时长短，保留原构图'
    return 'push',106,'画面较稳定，用轻推引导视线'


def direction(text,old,stats,remote=False):
    if not remote:return local(text,old,stats)
    response=llm.request_json(llm.saved_key(),SYSTEM,
        dict(feedback=text,metrics=stats,prior={k:old[k] for k in ('motion','zoom')}),260)
    return parse_direction(response)


def directions(rows):
    system=SYSTEM+(' 本次按输入数组逐项规划，固定近景对应 focus，慢慢推近对应 push。'
                   '仅输出一个 JSON 对象，moves 数组按输入顺序返回，每项必须含 motion、zoom、reason 三个字段。')
    result=llm.request_json(llm.saved_key(),system,dict(notes=rows),130*len(rows))
    check(type(result) is dict and set(result)=={'moves'} and type(result['moves']) is list
          and len(result['moves'])==len(rows),'模型返回的运镜数量不符，未改动影片')
    return [parse_direction(row) for row in result['moves']]


def parse_direction(response):
    check(type(response) is dict and set(response)=={'motion','zoom','reason'},'模型返回了不支持的操作')
    why=response['reason']
    check(type(why) is str and 0<len(why)<=48 and why.isprintable(),'模型理由不合法')
    llm.no_secret(why)
    check(response['motion']!='clarify',why)
    validate(dict(DEFAULT,motion=response['motion'],zoom=response['zoom']))
    return response['motion'],response['zoom'],why


def guard(m,z,stats):
    risks=[]
    if min(stats['brightness'])<32 or max(stats['brightness'])>226:risks.append('明暗需目检')
    if stats['frames']<36 and m in ('push','pull'):
        m,z='still',100
        risks.append('短镜取消运镜')
    margin=stats.get('margin',128)
    if margin<16 and z>100:
        limit=int(12800/(128-max(0,margin-3)))
        if z>=limit:
            z=min(z,limit)
            if z==100:m='still'
            risks.append('上下沿细节需保护')
    if stats['edge']>=12 and z>104:
        z=104
        risks.append('边缘细节多，限幅')
    if stats['change']>=24 and m in ('push','pull') and z>103:
        z=103
        risks.append('变化大，限幅')
    return m,z,'、'.join(risks)


def plan(project,i,text,role,group=False,remote=False,sequence=False,prepared=None,caption_margin=None):
    i=target(text,i,project.rows)
    llm.no_secret(role)
    validate(dict(DEFAULT,role=role,note=text))
    rows=copy.deepcopy(project.rows)
    old=rows[i].get('review',DEFAULT)
    targets=[i]
    if group:
        check(role and role==old['role'],'请先为当前镜绑定同名角色')
        targets=[j for j,c in enumerate(rows) if c.get('review',DEFAULT)['role']==role]
        check(len(targets)>1,'还没有其他镜绑定这个角色')
    if sequence:
        check(not remote and not group and 2<=len(rows)<=8,'自动编排支持 2–8 个短镜头')
        targets=list(range(len(rows)))
    check(len(targets)<=8,'一次最多安排 8 镜')
    details=[]
    for j in targets:
        c=rows[j]
        prev=c.get('review',DEFAULT)
        stats=prepared[0] if prepared else sample(project.sources[c['source']],c)
        if caption_margin is not None:
            stats=dict(stats,margin=caption_margin)
        if sequence:
            motion,zoom,why=local('自动',prev,stats)
            if j==0 or (j>1 and j%2==0 and j<len(rows)-1):
                motion,zoom,why='still',100,'留出稳定观察时间'
            elif j==len(rows)-1 and motion!='still':
                motion,zoom,why='pull',105,'缓拉交代环境'
        else:
            ask=text
            fixed=r'(?:双语)?字幕(?:保持不动|固定|不要动|保持原位|不动)'
            if re.search(fixed,text):
                check('layers' in project.sources[c['source']],'普通 MP4 的字幕已合成，需导入分层工程才能单独固定')
                ask=re.sub(fixed,'',text)
            motion,zoom,why=prepared[1] if prepared else direction(ask,old,stats,remote)
        layered='layers' in project.sources[c['source']]
        if layered:
            # The control track contains type that is absent from the moving plates.
            stats['margin']=128
        motion,zoom,risk=guard(motion,zoom,stats)
        if layered:
            if zoom>100:
                from .layers import headroom
                cap,_=headroom(project.sources[c['source']],c)
                if zoom>cap:
                    risk+=f' 页眉留白限制，{zoom}% → {cap}%'
                    zoom=cap
                    if cap==100:motion='still'
            risk+=f' · 背景 {100+(zoom-100)*.4:g}% · 标题与双语字幕固定'
        c['review']=dict(motion=motion,zoom=zoom,role=prev['role'] if sequence else role,note=text)
        validate(c['review'])
        details.append(f'{j+1:02}  {LABEL[motion]} {zoom}%  ·  {why} {risk}\n'
                       f"亮度 {' / '.join(map(str,stats['brightness']))}   帧差 {stats['change']}   边缘 {stats['edge']}")
    return project.propose(rows),'\n'.join(details),i
