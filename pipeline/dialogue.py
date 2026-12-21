"""Deterministic edits and explicitly enabled, non-writing model proposals."""
from dataclasses import dataclass
import re
from . import deepseek_text as cloud
from .edit_tools import ag, Conflict

NUMBER = r'(?:第\s*([一二两三四五六七八九十\d]+)\s*(?:个)?(?:镜头|镜|句|条)|[sS](\d{1,2})(?!\d))'
HERE = r'(?:这(?:一)?(?:句|镜|条)|当前(?:镜头|字幕|这句)|选中(?:的)?(?:镜头|字幕))'
TARGET = rf'(?:{NUMBER}|{HERE})'
EXACT = re.compile(rf'(?:请)?(?:帮我)?(?:把|将)?{TARGET}(?:的)?(?:中文)?(?:小)?(?:字幕|翻译)?\s*'
                   r'(?:改成|改为|换成|改作|替换为|写成)\s*[：:]?\s*(.+)')


@dataclass(frozen=True)
class Reply:
    kind: str
    shot: str
    text: str
    version: str


def target(message, selected, shots):
    found = list(re.finditer(TARGET, message))
    if len(found)!=1:
        raise ValueError('请指定一个镜头，例如“第二镜”或“这句”。')
    cn, sid = found[0].groups()
    if not (cn or sid):
        return selected
    number = (cn or sid).replace('两','二')
    if number.isdecimal():
        index = int(number)
    else:
        index = '一二三四五六七八'.find(number)+1 if len(number)==1 else 0
    if not 1 <= index <= len(shots):
        raise ValueError('找不到该镜头，请对照时间线选择。')
    return shots[index-1]['id']


class Dialogue:
    def __init__(self, session):
        self.session = session
        self.previous = None
        self.undo = None

    def _write(self, shot, text, version, undo=False):
        cloud.no_secret(text)
        old = self.session.call('shot', version=version, shot=shot)['zh']
        if text == old:
            return Reply('answer', shot, '原字幕与新内容相同，已保留原稿。', version)
        self.session.call('edit', version=version, shot=shot, text=text)
        current = self.session.version
        self.undo = None if undo else Reply('undo',shot,old,current)
        self.previous = None
        return Reply('edited',shot,text,current)

    def apply(self, proposal):
        if proposal is not self.previous or proposal is None or proposal.kind!='suggest':
            raise Conflict('建议已失效，请重新发送。')
        return self._write(proposal.shot,proposal.text,proposal.version)

    def submit(self, instruction, selected, key=''):
        message = instruction.strip()
        cloud.no_secret(message)
        if not 0<len(message)<=240 or not message.isprintable():
            raise ValueError('请输入 1 到 240 个可见字符。')
        version = self.session.version
        shots = self.session.call('timeline', version=version)
        if message.rstrip('。！!') in ('撤销','撤销上一条','撤销上一步','撤销上次修改','撤销刚才的修改'):
            prev = self.undo
            if not prev or prev.version!=version:
                raise Conflict('本会话没有可以安全撤销的上一步改稿。')
            return self._write(prev.shot,prev.text,version,undo=True)
        last = self.previous
        if (last and (last.shot,last.version)==(selected,version)
                and re.match(r'^(?:再|还是|换个|换一种|继续|更)',message)
                and not re.search(TARGET,message)):
            shot = last.shot
        else:
            shot = target(message,selected,shots)
        row = self.session.call('shot',shot=shot,version=version)
        if re.fullmatch(rf'(?:请)?(?:定位到|跳到|看一下|看看|查看|对比|预览|打开)?{TARGET}(?:的)?(?:字幕)?[。！!]?',message):
            return Reply('focus',shot,row['zh'],version)
        exact = EXACT.fullmatch(message)
        if exact:
            text = exact[3].strip()
            quoted = re.fullmatch(r'(?:“([^”]+)”|"([^"]+)"|「([^」]+)」)[。.!！]?',text)
            if quoted:
                return self._write(shot,next(t for t in quoted.groups() if t),version)
            if re.search(r'[“”"「」]|再把|并且|然后|并发|并导出',text):
                raise ValueError('请用一对引号标出新的完整字幕，一次改一句。')
            if not re.search(r'更|[点些]$|一点|口语|自然|风格|精简|简短|语气|版本|说法|诗意|简洁|生动|一下|符合|通俗|文艺|押韵|幽默',text):
                return self._write(shot,text,version)
        if not key:
            raise ValueError('自由改写需要启用 DeepSeek。也可以直接说“第二镜改成「云遮住了月亮。」”。')
        prior = last.text if last and (last.shot,last.version)==(shot,version) else ''
        kind, text = cloud.suggest(key, message, row, prior)
        self.session.call('shot',shot=shot,version=version)
        if kind=='suggest':
            ag.translation(text)
            if ag.duration(row['en'],text)!=row['seconds']:
                raise ValueError('建议会改变镜长，未应用。请要求更短的译文。')
        result = Reply(kind,shot,text,version)
        self.previous = result if kind=='suggest' else None
        return result
