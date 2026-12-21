"""Propose text only. Compile the edited, approved version through the local producer."""
import re
from . import agent_production as ag, deepseek_text as cloud, voiceflow as wf
from .executor import check

STYLES = {'guide':'晨野向导','flight':'晨野飞蛾', 'focus':'月面环绕', 'beat':'三拍波形', 'veil':'云层遮月'}
AUDIENCES = ('英语入门', '四六级复习')
FIELDS = ('en', 'zh', 'title', 'basis', 'intent', 'need')
CHOICES = ('主题', '稿件', '配乐', '风格')
# One visual observation, one definition and one example per sense.
SCENES = {
    'guide': ('Meet our guide.', '认识一下我们的向导。', 'Our guide', '橙色围巾和圆框眼镜'),
    'flight': ('Watch the moth above the flowers.', '看花丛上方的飞蛾。', 'Above the flowers', '飞蛾在花间振翅'),
    'focus': ('Follow the golden dot.', '跟着金点走。', 'Follow the dot', '金点绕月一周'),
    'beat': ('Count the flashes. One, two, three.', '数一数闪光。一、二、三。', 'Count the flashes', '扫描线依次点亮三个波峰'),
    'veil': ('Watch the cloud cross the moon.', '看云朵飘过月亮。', 'Watch the cloud', '云层遮挡月面后移开'),
}
WORDS = {
    'greet': ('guide','say hello','打招呼','Our guide waves to greet us.','向导挥手向我们问好。'),
    'nod': ('guide','move your head down and up','点头','A nod can mean yes.','点头可以表示同意。'),
    'hover': ('flight','stay in the air','悬停','The moth can hover above a flower.','飞蛾能悬停在花的上方。'),
    'flutter': ('flight','move with light beats','轻快地振动','The wings flutter in the sun.','翅膀在阳光下轻颤。'),
    'orbit': ('focus', 'move around an object', '绕物体运行', 'The dot orbits the moon.', '金点绕着月亮转。'),
    'revolve': ('focus', 'turn around a center', '绕中心旋转', 'The dot revolves around the moon.', '金点围着月亮转。'),
    'rhythm': ('beat', 'a pattern of beats', '节奏', 'Tap along with the rhythm.', '跟着节奏轻敲。'),
    'pulse': ('beat', 'a regular beat', '有规律的搏动', 'Feel the pulse of the music.', '感受音乐的律动。'),
    'conceal': ('veil', 'keep out of sight', '遮住', 'Clouds conceal the moon.', '云遮住了月亮。'),
    'reveal': ('veil', 'bring into view', '显露', 'The clouds part to reveal the moon.', '云散月现。'),
}
PROMPT = """只输出 JSON。给指定受众做单个英语词的竖屏短课，主题中必须有目标英文原词。
格式 {"word":"英文原词","style":"focus","shots":[{"en":"英文配音","zh":"简中译文",
"title":"英文画面短语","basis":"例句或可见线索","intent":"这镜的教学意图","need":"无或缺少的素材"}]}。
三镜依次用可见现象引入、释义、含该词的语境例句。每句英文限六词、40个字符，只用英文字母、空格和英文标点 ,.!?'- 。
title 最多18个英文字符，zh 最多16字，其他说明各限36字。只选一种图解贯穿全片，focus 金点绕月，
beat 扫描线依次点亮三峰，veil 云层遮月。缺其他视觉素材请写明。不要编造出处、操作指令或链接。"""


def plain(value, limit):
    check(type(value) is str and value.strip() and len(value) <= limit and value.isprintable(),
          f'请填写单行文本，最多 {limit} 个字符')
    cloud.no_secret(value)
    return value.strip()


def inputs(theme, audience):
    theme = plain(theme, 160)
    check(audience in AUDIENCES, '请选择受众')
    return theme, re.findall('[a-zA-Z]+', theme.lower())


def local(tokens, audience):
    matches = set(tokens).intersection(WORDS)
    check(len(matches) == 1, '请指定一个本地词，如 Orbit。其他词可选云端起稿或手动制作。')
    key = matches.pop()
    word = key.capitalize()
    mode, gloss, meaning, example, translation = WORDS[key]
    en, zh, title, cue = SCENES[mode]
    definition = word+' is '+gloss if mode=='beat' else 'To '+key+' is to '+gloss
    rows = [(en, zh, title, cue, '先观察运动，再引出词义'),
            (definition+'.', word+' 在这里指'+meaning+'。', gloss, '本机词卡 · '+meaning, '用短语解释这一义项')]
    if audience == AUDIENCES[1]:
        rows.append(('What does this word mean?', '试着回忆这个词的意思。', 'Recall the meaning', cue, '例句前增加主动回忆'))
    rows.append((example, translation, 'In context', '自拟例句 · '+example, '将词义放进完整句子'))
    return dict(word=word, style=mode, shots=[dict(zip(FIELDS, (*r,'无'))) for r in rows])


def propose(theme, audience, *, online=False):
    theme, tokens = inputs(theme, audience)
    if online:
        raw = cloud.request_json(cloud.saved_key(), PROMPT, dict(theme=theme, audience=audience), 1200)
    else:
        raw = local(tokens, audience)
    check(type(raw) is dict and set(raw) == {'word','style','shots'}, '起稿格式无效')
    music = '暖调琶音' if raw['style']=='focus' else '电子轻拨弦'
    draft = dict(raw, theme=theme, audience=audience, music=music)
    if draft['style'] in ('guide','flight'):
        check(isinstance(draft['shots'],list),'缺少镜头列表')
        draft['cast'] = ag.continuity.defaults(len(draft['shots']),draft['style'])
        if draft['word']=='Nod':
            draft['cast'][-1]['pose'] = 'nod'
        if draft['word']=='Hover':
            for ref in draft['cast']:
                ref['pose'] = 'hover'
    review(draft)
    return draft


def review(d):
    check(type(d) is dict and set(d)-{'tone','lengths'} == {'theme','audience','word','shots','music','style'} | ({'cast'} if d.get('style') in ('guide','flight') else set()), '稿件字段不匹配')
    _, tokens = inputs(d['theme'], d['audience'])
    word = plain(d['word'], 22)
    check(word == d['word'] and re.fullmatch('[A-Za-z]+',word), '目标词须为单个英语单词')
    check(word.lower() in tokens, '稿件用词与主题不一致')
    check(type(d['shots']) is list and 2 <= len(d['shots']) <= 5, '编导稿需要 2 至 5 镜')
    lines = []
    for i, row in enumerate(d['shots'], 1):
        check(type(row) is dict and set(row) == set(FIELDS), f'第 {i} 镜字段不匹配')
        lines.append([plain(row[k], 80) for k in FIELDS][:3])
    check(any(re.search(r'\b'+re.escape(word)+r'\b', en, re.I) for en, _, _ in lines), '至少一句配音需包含目标原词')
    script = dict(word=word, lines=lines)
    options = {k:d[k] for k in ('style','music','audience')}
    for k in ('tone','lengths'):
        if k in d:options[k]=d[k]
    if 'cast' in d:
        options['cast'] = d['cast']
    plan = ag.plan(script, **options)
    b = plan['brief']
    check(b['duration'] <= 24, '本版分镜限 24 秒，请缩短台词')
    # Sign exactly the affected decisions. A new visual does not change narration.
    topic = [d['theme'], d['audience'], word]
    approval = dict(zip(CHOICES, map(wf.key, [topic, [topic, d['shots'], d.get('tone','style'), d.get('lengths')], d['music'],
                                             [d['style'], d.get('cast'), plan['lock'], [s['need'] for s in d['shots']]]])))
    return script, options, plan, approval


def archive(root, draft):
    review(draft)
    return _store(root, draft)


def _store(root, draft):
    folder = root/'storyboards'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/(wf.key(draft)+'.json')
    wf.atomic(path, draft)
    return path


def restore(path):
    draft = wf.read(path)
    check(path.stem == wf.key(draft), '稿件版本校验失败')
    review(draft)
    return draft


def delivery(root, draft):
    from .quick_edit import Draft
    version = wf.key(draft)
    path = root/'storyboards'/(version+'.run.json')
    if not path.exists():
        return None
    receipt = wf.read(path)
    plan = review(draft)[2]
    check(receipt['version']==version and receipt['plan']==plan['id'], '制作记录与分镜不匹配')
    run = receipt['run']
    edit = Draft(root,run)
    check(wf.read(root/'runs'/run/'plan.json')==plan, '制作版本不匹配')
    return dict(run=run,package=str(edit.package.relative_to(root)))


def produce(root, draft, approvals, progress=None):
    script, options, plan, expected = review(draft)
    check(approvals == expected, '主题、稿件、配乐或风格尚未确认或已变更')
    path = _store(root, draft)
    state = ag.run(script, root=root, locked=plan['lock'], progress=progress, **options)
    wf.atomic(path.with_suffix('.run.json'), dict(version=path.stem, run=state['run'], plan=state['plan']))
    return state
