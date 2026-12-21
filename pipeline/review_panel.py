"""Shot review UI. A is always the local cut. B only comes from Resolve."""
import tkinter as tk
from tkinter import messagebox,filedialog
from pathlib import Path
from . import native_review as native, review_ops as ops, cut_media as media
from .cut_project import Project,check
from .cut_desk import btn,row,text,entry,fill,PANEL,MUTED,MINT,BLACK,INK,FONT

EXAMPLE=[dict(source=0,a=i*120,b=i*120+120,review=dict(role='向导',motion=m,zoom=z,note=t))
         for i,(m,z,t) in enumerate([('still',100,'保留开头'),('push',110,'第二镜慢慢推近一点'),('focus',105,'轻微收紧构图')])]
A_SHA='cb5957d03b294173c3ae57de49b6f18a90be1b262ab92287cf5a728a13de404f'
B_SHA='65296d5ac271abe33c8c94398d83d0d49021a7acc1aa86f1df81729fa770ec69'


C_SHA='23cd4d4dc47d16aa9e14f4f40493dd5450f8dcc943aa1a23057d8218e8cca6e2'
REVISED=[EXAMPLE[0],dict(EXAMPLE[1],review=dict(EXAMPLE[1]['review'],zoom=105,note='推得太猛了，慢一点')),EXAMPLE[2]]


DEMO_B='2ae41b1445ddb788aa5952ea8f1bc1b6850f70b6366d0b47c99374d1e828dddc'
DEMO_MANIFEST='ed3f695e8f1353ecff7593802b9142651e946d73e6125461296db4911b071b0d'
DEMO_ROWS=[dict(source=0,a=i*120,b=i*120+120,review=dict(native.DEFAULT,role='向导'))
           for i in range(3)]
DEMO_ROWS[1]['review'].update(motion='push',zoom=106,note='第二镜人物慢慢推近，字幕保持不动')


class Review:
    def __init__(self,desk,parent):
        self.d=desk
        self.demo_versions=[]
        self.box=b=tk.Frame(parent,bg=PANEL)
        self.selected=self.proposal=self.result=self.signature=self.job=None
        self.show=False
        self.heading=text(b,'',MINT,14,fill='x',pady=(0,5))
        bar=row(b,PANEL)
        text(bar,'角色  ',MUTED,13,side='left')
        self.role=entry(bar,width=8,side='left')
        btn(bar,'绑定角色',self.bind)
        btn(bar,'复用镜头',self.reuse)
        text(b,'说说这镜哪里需要改',MUTED,13,fill='x',pady=(4,0))
        self.prompt=entry(b,fill='x',pady=4)
        self.prompt.bind('<Return>',lambda e:self.plan())
        bar=row(b,PANEL)
        self.local=btn(bar,'给方案',self.plan,True)
        btn(bar,'同角色',lambda:self.plan(group=True))
        btn(bar,'自动编排',lambda:self.plan(sequence=True))
        bar=row(b,PANEL,side='bottom',pady=4)
        self.send_btn=btn(bar,'送达芬奇',self.send,True)
        self.read_btn=btn(bar,'读回 B',self.read)
        self.switch_btn=btn(bar,'看 B',self.switch)
        bar=row(b,PANEL,side='bottom',pady=4)
        self.apply=btn(bar,'确认方案',self.confirm)
        btn(bar,'DeepSeek 提案 ↗',lambda:self.plan(remote=True))
        self.card=tk.Text(b,bg=BLACK,fg=INK,relief='flat',font=(FONT,-13),wrap='char',
                          padx=9,pady=6,spacing1=2,height=5,width=30)
        self.card.pack(fill='both',expand=True,pady=(6,0))

    def tell(self,msg):
        self.card.config(state='normal')
        self.card.delete('1.0','end')
        self.card.insert('end',msg)
        self.card.config(state='disabled')

    def signature_of(self):
        p=self.d.project
        return (p.rows,tuple(s.get('layers',s['sha']) for s in p.sources))

    def reset(self):
        self.selected=self.proposal=None
        if not self.available():
            for sig,result in self.demo_versions:
                if sig==self.signature_of():
                    self.result=result
                    self.signature=sig
                    break
        self.show=False
        self.apply.config(state='disabled')
        self.switch_btn.config(text='看 B',state='disabled')
        self.heading.config(text='逐镜反馈  /  DaVinci Resolve')
        fill(self.role,'')
        fill(self.prompt,'')
        self.tell('点击「分层示例」试试只推近人物，让字幕留在原位。\n\n点时间线选镜，输入你觉得哪里不对。可试「太远了，慢慢推近一点」。\n\n本地规则默认离线。模型提案另行确认。')

    def available(self):
        return self.result is not None and self.signature==self.signature_of()

    def focus(self):
        d=self.d
        self.switch_btn.config(text='看 A' if self.show else '看 B',state='normal' if self.available() else 'disabled')
        if self.selected==d.i:return
        self.selected=d.i
        self.proposal=None
        self.apply.config(state='disabled')
        c=d.project.rows[d.i]
        r=c.get('review',native.DEFAULT)
        self.heading.config(text=f"镜头 {d.i+1:02}    {ops.LABEL[r['motion']]} {r['zoom']}%    ·    {(c['b']-c['a'])/30:.2f} s")
        fill(self.role,r['role'])
        fill(self.prompt,'')
        context='当前记录  '+r['note'] if r['note'] else '上栏绑定角色，下栏填写反馈。'
        if 'layers' in d.project.sources[c['source']]:
            self.tell('5 条画面轨  /  3 条声音轨\n'
                      f"人物 {r['zoom']}%   ·   背景 {100+(r['zoom']-100)*.4:g}%\n"
                      '标题、英文、中文固定。人声、配乐、音效独立。\n\n'+context)
            return
        self.tell(context+'\n\n可试「太远了，慢慢推近」「太猛了」「保持静止」。自动编排会分析 2–8 个短镜。\n\n'+
                  ('可切换 A 原剪和 B 达芬奇返片。' if self.available() else '调整须送达芬奇渲染后读回 B 才可见。'))

    def layered(self,demo=False):
        from .layers import open_project
        d=self.d
        if not d.can_leave():return
        folder=media.DEMO/'Guide' if demo else filedialog.askdirectory(
            parent=d.root,title='选择编导台生成的分层包，内含 layers.json')
        if not folder:return
        prompt='第二镜人物慢慢推近，字幕保持不动'
        def load():
            project=open_project(folder)
            if not demo:return project,[]
            result=media.inspect(Path(folder)/'Preview.mp4')
            check(result['sha']==DEMO_B and project.sources[0]['layers']==DEMO_MANIFEST,'示例与渲染版本不匹配')
            return project,[((DEMO_ROWS,(DEMO_MANIFEST,)),result)]
        def accept(answer):
            d.project,self.demo_versions=answer
            self.result=self.signature=self.job=None
            d.project.pending=None
            d.tab(None)
            d.refresh('分层包已核验。点「给方案」后确认，匹配预渲染示例即可看 B。' if demo else
                      '已载入分层工程。确认方案后送达芬奇，渲染完成再读回 B。',1 if demo else 0,222 if demo else 0)
            if demo:fill(self.prompt,prompt)
        d.task('校验角色、字幕与分轨',load,accept)

    def demo(self):
        d=self.d
        if not d.can_leave():return
        p=Project(edit=True,export=True)
        def load():
            p.add([media.DEMO/'Welcome.mp4'])
            p.replace(EXAMPLE)
            result=media.inspect(media.DEMO/'Welcome-B.mp4')
            check((p.sources[0]['sha'],result['sha'])==(A_SHA,B_SHA),'演示片与渲染记录不匹配')
            revised=media.inspect(media.DEMO/'Welcome-C.mp4')
            check(revised['sha']==C_SHA,'演示返工版本不匹配')
            return result,revised
        def done(pair):
            result,revised=pair
            d.project=p
            self.demo_versions=[((EXAMPLE,(A_SHA,)),result),((REVISED,(A_SHA,)),revised)]
            self.result=result
            self.signature=self.signature_of()
            d.tab(None)
            d.refresh('已定位第二镜末段。点「看 B」对照达芬奇缓推，或输入新的反馈。',1,222)
            fill(self.prompt,'推得太猛了，慢一点')
        d.task('核对实测短片',load,done)

    def bind(self):
        d=self.d
        if d.busy or not d.duration:return
        role=self.role.get().strip()
        ops.llm.no_secret(role)
        rows=d.project.rows.copy()
        c=rows[d.i]
        rows[d.i]=dict(c,review=dict(c.get('review',native.DEFAULT),role=role))
        d.project.replace(rows)
        d.refresh('已更新角色标签。使用相同名称可一起调整。',d.i,d.head)

    def reuse(self):
        d=self.d
        if d.busy or not d.duration:return
        rows=d.project.rows.copy()
        rows.insert(d.i+1,rows[d.i])
        d.project.replace(rows)
        d.refresh('复用同一素材、角色和入出点，可独立修改。',d.i+1)

    def fields(self):
        return self.d.i,self.prompt.get().strip(),self.role.get().strip()

    def plan(self,group=False,remote=False,sequence=False):
        d=self.d
        if d.busy:return
        check(d.duration,'先导入短片或点左侧「12 秒审片」')
        fields=self.fields()
        i,note,role=fields
        if sequence:note='自动编排'
        j=ops.target(note,i,d.project.rows)
        if j!=i:
            check(not group,'请先选中要联动的角色')
            role=d.project.rows[j].get('review',native.DEFAULT)['role']
        if remote and not messagebox.askokcancel('发送给 DeepSeek？',
                 '将发送这条反馈、时长、亮度、帧差、边缘指标和当前运镜参数。不会附加视频、角色标签或文件路径。使用已配置的账号，可能计费。\n\n'+note,parent=d.root):return
        self.apply.config(state='disabled')
        self.proposal=None
        def done(answer):
            p,details,j=answer
            check(fields==self.fields(),'输入已更改，请重新给方案')
            self.proposal=fields,p,j
            self.tell(('DeepSeek' if remote else '本地抽帧')+'  /  待确认\n'+details)
            self.apply.config(state='normal')
            d.say('检查建议后确认。原剪保持不变，达芬奇执行运镜。')
        d.task('模型提案' if remote else '抽帧与构图检查',
               lambda:ops.plan(d.project,i,note,role,group,remote,sequence),done)

    def confirm(self):
        d=self.d
        if d.busy:return
        check(self.proposal and self.proposal[0]==self.fields(),'请重新生成方案')
        _,p,i=self.proposal
        d.project.call('confirm',version=p['version'],token=p['token'])
        hit=any(sig==self.signature_of() for sig,_ in self.demo_versions)
        msg='匹配到随包预先渲染的示例。点「看 B」检查新版，Ctrl+Z 可返回。' if hit else '已记入工程。点「送达芬奇」制作新版，Ctrl+Z 可撤销。'
        d.refresh(msg,i,d.head if i==d.i else None)

    def send(self):
        d=self.d
        if d.busy:return
        check(d.duration,'先导入短片')
        check(not self.proposal,'请先确认方案')
        if any('layers' in d.project.sources[c['source']] for c in d.project.rows):
            check(len({c['source'] for c in d.project.rows})==1,'请将分层镜头和普通素材分别交接')
        folder=filedialog.askdirectory(parent=d.root,title='选择本机交接目录，保留其中的素材副本')
        if not folder:return
        if not messagebox.askokcancel('生成独立达芬奇工程任务',
            '将复制引用的整份源文件，更新个人脚本菜单 JingJian Review（替换上一条待执行任务）。\n\n'
            '在达芬奇本地空白工程执行菜单后，才会新建独立工程、制作 A/B 时间线并渲染 MP4。',parent=d.root):return
        def done(job):
            self.job=job
            self.tell(f'{job.name}\n达芬奇 → 打开本地空白 JJ_Inbox → 工作区 → 脚本 → JingJian Review。渲染完成后点「读回 B」。\n{job}')
            d.say('请在达芬奇中运行菜单。首次安装若未显示，请保存工程并重启达芬奇。')
        d.task('复制素材并安装本机菜单',lambda:native.prepare(folder,d.project.sources,d.project.rows,add_menu=True),done)

    def read(self):
        d=self.d
        if d.busy or not d.duration:return
        path=filedialog.askdirectory(parent=d.root,title='选择含 review.json 的 JJ_ 文件夹',initialdir=str(self.job or Path.home()))
        if not path:return
        def done(result):
            self.result=result
            self.signature=self.signature_of()
            self.job=Path(path)
            self.show=True
            d.say('已核对两份时间线及返片规格。当前显示 B，点「看 A」对照原剪。')
            d.seek(d.head)
        d.task('核对达芬奇返片',lambda:native.returned(path,d.project.sources,d.project.rows),done)

    def switch(self):
        if self.d.busy:return
        check(self.available(),'返片已过期')
        self.show=not self.show
        self.d.say('当前显示达芬奇返片' if self.show else '当前显示原剪')
        self.d.seek(self.d.head)
