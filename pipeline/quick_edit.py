"""Local caption edits over a verified delivery. Head lives outside the render cache."""
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from . import agent_production as ag, voiceflow as wf, range_preview as ranges
from .executor import check, verified, shelf


class Conflict(ValueError):
    "An edit was made against a stale project or revision."


class Draft:
    def __init__(self, root, run):
        check(re.fullmatch('[0-9a-f]{64}', run), '版本编号无效')
        self.root, self.run = Path(root), run
        job = self.root / 'runs' / run
        state = wf.read(job / 'state.json')
        plan = wf.read(job / 'plan.json')
        check(state['status'] == 'ready' and state['run'] == run and
              plan.pop('id') == state['plan'] == wf.key(plan), '请先完成此版本的交付检查')
        self.package = self.root / 'deliveries' / run
        handoff = state['nodes'][-1]
        check(handoff['id'] == 'handoff' and verified(self.package, handoff['key']), '交付已变更')
        self.files = wf.read(self.package / 'receipt.json')['files']
        self.lock = plan['lock']
        shelf.resolve(self.lock)
        self.topic = plan['brief']['topic']
        brief = plan['brief']
        self.shots = brief['shots']
        self.options = dict(style=self.shots[0]['direction'].split('|')[0],
                            music=brief['music'], audience=brief['audience'])
        if 'tone' in brief:
            self.options['tone']=brief['tone']
        if any(ag.duration(s['en'],s['zh'])!=s['seconds'] for s in self.shots):
            self.options['lengths']=[s['seconds'] for s in self.shots]
        if 'cast' in self.shots[0]:
            self.options['cast'] = [s['cast'] for s in self.shots]
        self.cues = wf.read(self.package / 'timings.json')
        start = 0
        self.index = {}
        for i, (shot, cue) in enumerate(zip(self.shots, self.cues, strict=True), 1):
            end = start + shot['seconds'] * 30
            check(shot['id'] == f's{i:02}' and cue['until'] == end * 1600 and
                  all(shot[k] == cue[k] for k in ('id', 'zh', 'en')), '镜头或字幕错版')
            self.index[shot['id']] = dict(shot, start=start, end=end, clip=f"{i:02}-{shot['id']}.mp4")
            start = end
        self.head = self.root / 'drafts' / run / 'head.json'
        self.job, self.plan, self.handoff = job, state['plan'], handoff['key']
        self.pins = {p: wf.digest(p) for p in (job/'plan.json', self.package/'receipt.json')}
        self._last = None
        self.version = self._read()
        for key, text in self.version['changes'].items():
            self._validate(key, text)

    def _read(self):
        if not self.head.exists():
            return dict(base=self.run, revision=0, changes={})
        data = wf.read(self.head)
        check(data['base'] == self.run and data.pop('checksum') == wf.key(data), '草稿版本损坏')
        return data

    def shot(self, key):
        check(key in self.index, '未找到镜头')
        item = self.index[key]
        return dict(item, zh=self.version['changes'].get(key, item['zh']))

    def timeline(self):
        return [self.shot(key) for key in self.index]

    def _validate(self, key, text):
        item = self.shot(key)
        ag.translation(text)
        check(ag.duration(item['en'], text) <= item['seconds'] if 'lengths' in self.options else
              ag.duration(item['en'], text) == item['seconds'], '会改变镜长，请返回完整制作')

    def _save(self, changes, expected):
        with wf.exclusive(self.head.parent):
            self._sources(expected, [self.index[k]['clip'] for k in changes])
            new = dict(base=self.run, revision=expected + 1, changes=changes)
            wf.atomic(self.head, dict(new, checksum=wf.key(new)))
            self.version = new
            self._last = None
        return new['revision']

    def edit(self, key, text, expected):
        self._validate(key, text)
        return self._save({**self.version['changes'], key: text}, expected)

    def rollback(self, expected):
        return self._save({}, expected)

    def _captions(self):
        return [dict(c, zh=self.shot(c['id'])['zh']) for c in self.cues]

    def preview(self, key, *, original=False):
        revision = self.version['revision']
        shot = self.shot(key)
        self._sources(revision, [shot['clip']])
        clip = self.package / shot['clip']
        cues = self.cues if original else self._captions()
        mid = (shot['start'] + shot['end']) // 2
        with TemporaryDirectory(dir=self.root) as folder:
            tmp = Path(folder)
            ag.write_captions(tmp, cues)
            ag.pic.command(tmp, '-ss', str((mid - shot['start']) / 30), '-i', clip,
                           '-vf', f'setpts=PTS+{mid}/(30*TB),' + ag.FILTER,
                           '-frames:v', '1', '-threads', '1', 'frame.png')
            with Image.open(tmp / 'frame.png') as img:
                self._sources(revision, [shot['clip']])
                return img.convert('RGB')

    def compare(self, key):
        return self.preview(key, original=True), self.preview(key)

    def export(self, expected):
        with wf.exclusive(self.head.parent):
            self._sources(expected, self.files)
            rows = [[s['en'], s['zh'], s['direction'].split('|', 1)[1]] for s in self.timeline()]
            return ag.run(dict(word=self.topic, lines=rows), root=self.root, locked=self.lock, **self.options)

    def _active(self, revision):
        if type(revision) is not int or self.version['revision'] != revision or self._read() != self.version:
            raise Conflict('版本已更新，请刷新时间线')

    def _sources(self, revision, files):
        self._active(revision)
        shelf.resolve(self.lock)
        state = wf.read(self.job/'state.json')
        check(state['status']=='ready' and state['run']==self.run and state['plan']==self.plan
              and state['nodes'][-1]['id']=='handoff' and state['nodes'][-1]['key']==self.handoff,
              '制作版本已改变，请重新打开')
        for path, digest in self.pins.items():
            check(wf.digest(path) == digest, '交付版本已改变，请重新打开')
        for name in {'timings.json', *files}:
            path = self.package / name
            check(path.resolve().parent == self.package.resolve() and wf.digest(path)==self.files[name],
                  '区间素材已改变，请重新打开')

    def _range_sources(self, start, end, expected):
        spans = ranges.parts(self.timeline(), start, end)
        self._sources(expected, ['mix.wav', *(s[0] for s in spans)])
        return spans

    def interval(self, start, end, expected):
        spans = self._range_sources(start, end, expected)
        item = self._last
        if item and (item.start, item.end, item.revision) == (start, end, expected):
            return item
        self._last = None
        with TemporaryDirectory(dir=self.root) as folder:
            tmp = Path(folder)
            ag.write_captions(tmp, self._captions())
            data = ranges.encode(tmp, self.package, spans, start, end)
        with wf.exclusive(self.head.parent):
            self._range_sources(start, end, expected)
            self._last = ranges.Segment(start, end, expected, data)
            return self._last

    def play(self, segment, *, volume=45):
        with wf.exclusive(self.head.parent):
            check(segment is not None and segment is self._last, '区间已失效，请重新生成')
            self._range_sources(segment.start, segment.end, segment.revision)
            return ranges.play(segment, volume)
