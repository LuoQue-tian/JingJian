"""Windows dialogue entry. No external calls without a per-action confirmation."""
from copy import deepcopy
from pathlib import Path
import os
import re
import sys
import tkinter as tk
from tkinter import filedialog as fd, messagebox, ttk, simpledialog

from . import studio_session as studio, deepseek_text, storyboard as sb, cut_media as media
from .cut_desk import Desk, Project, seconds, check
from .workbench import Workspace
from .workspace_widgets import row, text, entry, fill, btn, BG, PANEL, MINT, INK, BLACK, MUTED, GOLD, FONT, Surface, ComposerText, LINE, touch
from .studio_player import Monitor
from . import montage

TONES = {'Heart + Bella':'style','Bella':'bella'}


def listing(parent,height):
    box = tk.Listbox(parent,bg=PANEL,fg=INK,font=(FONT,-15),selectbackground=MINT,bd=0,highlightthickness=0,
                     selectforeground=BLACK,relief='flat',exportselection=False,height=height)
    box.pack(fill='x',pady=8)
    return box


class Dialogue(Workspace):
    def authorize(self,n,fields):
        return messagebox.askokcancel('确认使用 DeepSeek Flash',
              f'将发送{fields}，最多 {n} 次付费文本请求，不发送音视频。确认本次调用？',parent=self.root)

    def ask(self):
        if self.busy:return
        topic = self.topic.get().strip()
        check(0<len(topic)<=6000,'请输入 1–6000 字的创作需求')
        deepseek_text.no_secret(topic)
        if '人物混剪' in topic or '角色混剪' in topic:
            self.lookup_term=self.lookup.get().strip()
            def show(plan):
                self.outline=plan
                self.write_outline()
            if self.authorize(1,'人物混剪主题和段落角色'):
                self.work('制定人物混剪计划',lambda:montage.direct(topic),show)
            return
        if self.lookup.get().strip() or len(topic)>160 or not set(re.findall(r'[a-z]+',topic.lower())).intersection(sb.WORDS):
            from . import idea
            term=self.lookup.get().strip()
            suggested=idea.suggested_search(topic) if not term else ''
            if suggested:
                term=simpledialog.askstring('资料检索','建议查中文维基百科。可修改下方公开关键词，取消则只用本地参考。',
                                            initialvalue=suggested,parent=self.root) or ''
                self.ideate(topic,term.strip(),confirmed=True)
            else:
                self.ideate(topic,term)
            return
        topic=' '.join(topic.split())
        if self.authorize(1,'主题和受众'):
            self.work('整理分镜与制作方案',lambda:studio.propose(topic,True),self.script)

    def ideate(self,topic,term,previous=None,confirmed=False):
        from . import idea
        duration=self.override
        if previous is not None:
            change=topic.rsplit('修改要求：',1)[-1]
            duration=None if re.search(r'\d+\s*(秒|分钟|s\b)',change) else sum(x['seconds'] for x in previous['shots'])
        idea.spec(topic,duration)
        idea.research(topic)
        if term and not confirmed and not messagebox.askokcancel('核对公开检索词',
                f'本次向中文维基百科查询「{term}」，只发送这个检索词。摘要需人工核对。',parent=self.root):
            return
        if not self.authorize(1,'灵感、编导建议、公开摘要及上版台词（如有）'):
            return
        self.work('调研参考与编写脚本',
                  lambda:idea.propose(topic,term,True,self.messages.put,previous,duration),self.idea_editor)

    def idea_editor(self,draft):
        from . import idea
        self.clear()
        self.idea_draft=draft
        self.header.configure(text='编导方案   /   '+draft['title'][:18])
        top=row(self.body,padx=25,pady=(14,6))
        text(top,'片名   ',MUTED,14,side='left')
        self.film_title=entry(top,draft['title'],18,side='left')
        self.source_btn=btn(top,'调研依据',self.idea_sources)
        self.source_btn.pack_configure(side='right',padx=0)
        text(top,'稿件来源   '+draft['model'],MUTED,13,side='right',padx=12)
        if self.session:
            current=self.session
            btn(top,'返回审片',lambda:self.review(current)).pack_configure(side='right')
        text(self.body,draft['brief'][:58],INK,15,fill='x',padx=25,pady=(2,10))
        revision=Surface(self.body,edge='#dcdeea',radius=16,pad=15,shadow=True)
        revision.pack(side='bottom',fill='x',padx=18,pady=(6,10))
        line=row(revision.inner)
        text(line,'修改意见',MUTED,14,side='left',padx=(4,12))
        btn(line,'按意见重写',self.idea_rewrite).pack_configure(side='right')
        self.revision=ComposerText(line)
        self.revision.configure(font=(FONT,-15),height=2)
        self.revision.pack(side='left',fill='x',expand=True)
        self.revision.bind('<Shift-Return>',self.newline)
        self.revision.bind('<Return>',lambda _:self.idea_rewrite() or 'break')

        def combo(parent,choices,value,w):
            field=ttk.Combobox(parent,values=choices,state='readonly',width=w,font=(FONT,-14))
            field.set(value)
            return field
        options=row(self.body,side='bottom',padx=24,pady=4)
        self.film_ratio=combo(options,idea.RATIO,draft['ratio'],6)
        self.film_voice=combo(options,idea.VOICES,draft['voice'],13)
        self.film_music=combo(options,idea.MUSIC,draft['music'],9)
        for name,field in [('画幅',self.film_ratio),('旁白',self.film_voice),('配乐',self.film_music)]:
            text(options,name,MUTED,13,side='left',padx=(0,6))
            field.pack(side='left',padx=(0,14),ipady=3)
        self.film_make=btn(options,'确认脚本并制作 A',self.idea_make,True)
        self.film_make.pack_configure(side='right',padx=0)
        self.preview_film_btn=btn(options,'看构图',self.idea_preview)
        self.preview_film_btn.pack_configure(side='right')

        panel=tk.Frame(self.body,bg=BG)
        panel.pack(fill='both',expand=True,padx=24)
        panel.columnconfigure(3,weight=1)
        for i,title in enumerate(['镜号','画面','题签','字幕与旁白','秒数']):
            tk.Label(panel,text=title,anchor='w',fg=MUTED,bg=PANEL,font=(FONT,-13),padx=9,pady=6).grid(
                row=0,column=i,sticky='ew')
        self.film_fields=[]
        for i,shot in enumerate(draft['shots'],1):
            tk.Label(panel,text=f'{i:02}',bg=BG,fg=MINT,font=('Segoe UI',-14,'bold')).grid(row=i,column=0)
            fields=[combo(panel,idea.SCENES,shot['scene'],8)]
            for k,w in [('word',12),('line',32),('seconds',5)]:
                field=tk.Entry(panel,width=w,relief='flat',font=(FONT,-14),bg=BG,fg=INK,
                    highlightthickness=1,highlightcolor=MINT,highlightbackground=LINE,bd=0)
                field.insert(0,shot[k])
                fields.append(field)
            for j,field in enumerate(fields,1):
                field.grid(row=i,column=j,sticky='ew',ipady=4 if j>1 else 2,padx=7,pady=5)
            self.film_fields.append(fields)
        self.say(idea.script_advice(draft)+f'共 {len(draft["shots"])} 镜   ·   '
                 +('已查维基百科，请核对来源。' if draft['sources'] else '仅参考本地资料。')
                 +' 铁路场景保留对白字幕，题签用作备注。')

    def idea_sources(self):
        d=self.idea_draft
        r=d['reference']
        win=tk.Toplevel(self.root,bg=BG)
        win.title('调研依据与生成边界')
        box=tk.Text(win,width=80,height=23,font=(FONT,-15),wrap='char',bg=PANEL,fg=INK,padx=20,pady=18)
        box.pack(fill='both',expand=True)
        parts=[d['topic'],d['brief'],f'本地参考   /   {r["group"]}  ·  {r["reference"]}',
               f'同组 {r["examples"]} 条样片，每 10 秒画面变化峰数中位数 {r["peaksPer10s"]}。运动与闪光也会被计入，不能当剪切数。',
               r['rule'],'铁路场景使用 GPU 光影，其余为图形示意，素材仅作参考。剧情、引文和事实需要人工复核。']
        if d['sources']:
            parts.append('维基百科检索词   /   '+d['term'])
            parts.extend(s['title']+'\n'+s['url']+'\n'+s['excerpt'] for s in d['sources'])
        else:
            parts.append('未查询外部资料。')
        box.insert('1.0','\n\n'.join(parts))
        box.configure(state='disabled')

    def read_idea(self):
        d=deepcopy(self.idea_draft)
        d.update(title=self.film_title.get().strip(),voice=self.film_voice.get(),
                 music=self.film_music.get(),ratio=self.film_ratio.get())
        for s,fields in zip(d['shots'],self.film_fields):
            scene,word,caption,n=[f.get().strip() for f in fields]
            check(n.isdigit(),'请输入整秒')
            s.update(scene=scene,word=word,line=caption,seconds=int(n))
        if d['shots']!=self.idea_draft['shots'] or d['title']!=self.idea_draft['title']:
            d['edited']=True
        return d

    def idea_rewrite(self):
        d=self.read_idea()
        change=self.revision.get().strip()
        check(change,'请先写修改意见')
        self.ideate(d['topic']+'。修改要求：'+change,d['term'],d)

    def idea_preview(self):
        from . import idea_producer
        from PIL import ImageTk
        d=self.read_idea()
        def show(images):
            win=tk.Toplevel(self.root,bg=BG)
            self.preview_window=win
            win.title('构图预览   /   '+d['title'])
            win.frames=[]
            for i,image in enumerate(images):
                image.thumbnail((310,260))
                photo=ImageTk.PhotoImage(image)
                win.frames.append(photo)
                tk.Label(win,image=photo,bg=BG).grid(column=i%3,row=i//3,padx=5,pady=5)
        self.work('绘制各镜中间帧',lambda:idea_producer.stills(d),show)

    def idea_make(self):
        from . import idea_producer
        d=self.read_idea()
        idea_producer.validate(d)
        key=studio.wf.key(d)
        self.work('制作 A 版   /   中文配音、配乐与逐帧动效',
                  lambda:idea_producer.make(d,key,self.messages.put),self.review)

    def write_outline(self):
        self.clear('人物混剪')
        plan = self.outline
        panel = row(self.body,padx=22,pady=8)
        text(panel,'人物混剪   /   '+plan['topic'][:32],MINT,21)
        text(panel,f'{plan.get("model","本地草案")}  ·  按台词推进，保留原声。左侧是找镜意图，右侧填原字幕里出现的词。',INK,15,fill='x',pady=10)
        self.beats = []
        for beat in plan['beats']:
            line = row(panel,PANEL,pady=3)
            text(line,beat['role'],MINT,15,side='left',padx=12)
            intent = entry(line,beat['intent'],45,side='left',fill='x',expand=True,pady=7)
            query = entry(line,beat['query'],24,side='left',padx=12)
            self.beats.append((intent,query))
        text(panel,'用空格分隔多个备选词，留空跳过。每段最多选一句，按脚本重排。请回看动作和上下文。',MUTED,14,fill='x',pady=9)
        line = row(panel,pady=4)
        self.match_btn = btn(line,'选择授权 MP4 和 SRT',lambda:self.match('file'),True)
        btn(line,'改用原创动效',lambda:self.ideate(plan['topic'],self.lookup_term))
        if plan['preset']=='再跑一圈':
            self.trial_btn = btn(line,'试用自制跑道分镜',lambda:self.match('demo'))
        if self.material:
            self.retry_btn = btn(line,'用原素材重新匹配',lambda:self.match('again'))
        self.say('仅做字幕匹配。脚本不烧入画面，不生成台词或配乐。也可尝试「送别人物混剪」「武侠人物混剪」。')

    def match(self,mode):
        plan = self.outline
        for beat,(intent,query) in zip(plan['beats'],self.beats):
            beat.update(intent=intent.get().strip(),query=query.get().strip())
        montage.terms(plan)
        self.theme = plan['topic']
        if mode=='file':
            path = fd.askopenfilename(filetypes=[('本机授权视频','*.mp4')])
            if not path:
                return
            srt = fd.askopenfilename(filetypes=[('配套字幕','*.srt')])
            if not srt:
                return
            self.material = path,srt
        def search():
            if mode=='demo':
                from .track_demo import build
                self.material = build(studio.ROOT)
            return studio.search(*self.material,self.theme,outline=plan)
        self.work('按脚本查找完整字幕，检查句尾与切点',search,self.basket)

    def script(self,draft):
        self.clear('短课脚本')
        self.draft = draft
        panel = row(self.body,padx=35,pady=18)
        text(panel,draft['theme'],MINT,20)
        text(panel,f'建议用「{sb.STYLES[draft["style"]]}」做 {sum(draft["lengths"])} 秒竖屏短课，先观察，再释义，最后用例句巩固。',INK,17,fill='x',pady=12)
        text(panel,'英文旁白及字幕                                           中文翻译                                画面短语                  秒',MUTED,14)
        self.fields = []
        for i,shot in enumerate(draft['shots']):
            line = row(panel,PANEL,pady=4)
            values = [shot['en'],shot['zh'],shot['title'],draft['lengths'][i]]
            self.fields.append([entry(line,v,w,side='left',padx=5,pady=10,expand=True,fill='x')
                                for v,w in zip(values,(34,21,17,4))])
        line = row(panel,pady=20)
        def combo(label,options,value):
            text(line,label,MUTED,15,side='left')
            field = ttk.Combobox(line,values=list(options),state='readonly',width=17,font=(FONT,-14))
            field.set(value)
            field.pack(side='left',padx=12)
            return field
        self.tone = combo('英文音色',TONES,'Heart + Bella')
        self.music = combo('配乐',sb.ag.SCORES,draft['music'])
        self.make_btn = btn(line,'确认方案并制作 A',self.make,True)
        self.say('可直接修改每镜台词、翻译、标题和秒数。全片最多 24 秒。向导短课会额外生成分层轨道。')

    def make(self):
        draft = deepcopy(self.draft)
        for i,fields in enumerate(self.fields):
            en,zh,title,length = [f.get().strip() for f in fields]
            draft['shots'][i].update(en=en,zh=zh,title=title)
            check(length.isdigit(),'镜长请填写整秒')
            draft['lengths'][i] = int(length)
        draft.update(music=self.music.get(),tone=TONES[self.tone.get()])
        def produce():
            return studio.create(draft,sb.review(draft)[3],self.messages.put)
        self.work('制作 A 版   /   画面、配音、配乐与分轨',produce,self.review)

    def import_source(self):
        if self.busy:return
        theme = self.topic.get().strip() if self.view=='新对话' else ''
        if not theme or len(theme)>60:
            theme=simpledialog.askstring('从长片选段','想从原片里找什么？请填写字幕中的关键词。',parent=self.root)
            if not theme:return
        path = fd.askopenfilename(filetypes=[('本机授权视频','*.mp4')])
        if path:
            srt = fd.askopenfilename(filetypes=[('配套字幕','*.srt')])
            if srt:
                self.find(path,srt,theme)

    def find(self,path,srt,theme):
        self.outline = None
        self.theme = theme
        self.work('匹配字幕关键词并检测切点',lambda:studio.search(path,srt,theme),self.basket)

    def columns(self,title='字幕选段'):
        self.clear(title)
        outer=tk.Frame(self.body,bg=BG)
        outer.pack(fill='both',expand=True,padx=22,pady=16)
        right=tk.Frame(outer,bg=BG,width=415 if title=='审片' else 485)
        right.pack(side='right',fill='y')
        right.pack_propagate(False)
        tk.Frame(outer,bg=LINE,width=1).pack(side='right',fill='y',padx=18)
        left=tk.Frame(outer,bg=BG)
        left.pack(side='left',fill='both',expand=True)
        left.pack_propagate(False)
        self.monitor=Monitor(left)
        return right

    def basket(self,found):
        self.project,self.picks = found
        panel = self.columns()
        text(panel,'选段   /   '+self.theme[:18],MINT,21)
        text(panel,'脚本顺序  ·  字幕匹配  ·  原片秒数  ·  保留完整句' if self.outline
             else '字幕关键词匹配  ·  原片秒数  ·  仅在候选内裁短',MUTED,14)
        self.box = listing(panel,6)
        self.reason = text(panel,'',INK,15)
        self.reason.configure(wraplength=460,height=4)
        fields = row(panel,pady=8)
        text(fields,'入点  ',MUTED,side='left')
        self.a = entry(fields,width=8,side='left')
        text(fields,'   出点  ',MUTED,side='left')
        self.b = entry(fields,width=8,side='left')
        self.trim_btn = btn(fields,'应用并预览',self.trim)
        actions = row(panel,pady=10)
        self.keep_btn = btn(actions,'保留',lambda:self.pick(True))
        self.reject_btn = btn(actions,'排除',lambda:self.pick(False))
        self.rough_btn = btn(actions,'按保留段制作 A',self.assemble,True)
        if self.outline:
            self.rewrite_btn = btn(actions,'改脚本',self.write_outline)
        self.box.bind('<<ListboxSelect>>',lambda _:self.choose(self.box.curselection()[0]) if self.box.curselection() else None)
        self.say('点播放可听看完整候选。列表默认保留全部，请逐段确认。')
        self.choose(0)

    def choose(self,i):
        self.index = i
        self.box.delete(0,'end')
        for n,p in enumerate(self.picks,1):
            self.box.insert('end',f' {n:02}   {"保留" if p["keep"] else "排除"}    {p["start"]/30:.2f} – {p["end"]/30:.2f} 秒   {p.get("role", "")} {p["quote"][:10]}')
        self.box.selection_set(i)
        self.box.see(i)
        p = self.picks[i]
        self.reason.configure(text=f'“{p["quote"]}”\n{p["hit"]/30:g} 秒命中「{"、".join(p["words"])}」，取前后语境 {p["a"]/30:g}–{p["b"]/30:g} 秒。')
        if self.outline:
            missing = montage.missing(self.outline,self.picks)
            intent = self.outline['beats'][p['slot']]['intent']
            self.reason.configure(text=f'{intent[:27]}\n原句「{p["quote"][:22]}」 · 命中 {"、".join(p["words"])[:10]}\n'+montage.advice(self.outline,p))
            duration = sum(s['end']-s['start'] for s in self.picks if s['keep'])/30
            gaps = '未选入「'+'、'.join(missing)+'」，可改脚本。' if missing else ''
            self.say(f'已选 {duration:.1f} 秒。{gaps} 请听看候选，核对重排后的原意和动作。')
        fill(self.a,f'{p["start"]/30:.4f}')
        fill(self.b,f'{p["end"]/30:.4f}')
        self.monitor.load(self.project.sources[0]['path'],p['start'],p['end'])

    def trim(self):
        p = self.picks[self.index]
        a,b = seconds(self.a.get()),seconds(self.b.get())
        check(p['a']<=a<=p['hit']<b<=p['b'],'请保留命中点，且不要超出候选范围')
        if self.outline:
            check(b>=p['cueEnd'],'请保留完整字幕，出点过早')
        p.update(start=a,end=b)
        self.choose(self.index)
        self.monitor.play()

    def pick(self,keep):
        self.picks[self.index]['keep'] = keep
        self.choose(self.index)

    def assemble(self):
        self.work('组装主题粗剪',lambda:studio.rough(self.project,self.picks,self.theme,self.messages.put,outline=self.outline),self.review)

    def open(self):
        if self.busy:return
        path = fd.askopenfilename(initialdir=studio.ROOT,filetypes=[('镜间会话','session.json')])
        if path:
            self.restore(Path(path).parent)

    def restore(self,folder):
        self.work('核对源片、工程与返片',lambda:studio.Session.open(folder),self.review)

    def review(self,session,at=0):
        self.save_prompt()
        self.session=session
        self.comments=self.columns('审片')
        origin=session.data['origin']
        title=origin['draft']['word'] if 'draft' in origin else origin['theme']
        self.header.configure(text='审片   /   '+title[:24])
        self.show_version(at)

    def show_version(self,at):
        session=self.session
        d=session.data
        side=d['selected']
        panel=self.comments
        for child in panel.winfo_children():child.destroy()
        head=row(panel)
        self.show_a=btn(head,'看 A',lambda:self.switch('A'),side=='A')
        if 'B' in d:self.show_b=btn(head,'看 B',lambda:self.switch('B'),side=='B')
        self.export_btn=btn(head,'导出 '+side,self.export,True)
        self.export_btn.pack_configure(side='right',padx=0)
        tools=row(panel,pady=9)
        btn(tools,'原声 6 秒',self.audition)
        if d['origin'].get('idea'):
            self.idea_draft=d['origin']['idea']
            self.edit_film_btn=btn(tools,'看脚本',lambda:self.idea_editor(self.idea_draft))
        if d['origin'].get('outline'):
            self.script_btn=btn(tools,'对脚本',self.compare_script)
        self.monitor.load(session.path(side),0,d['frames'],at)
        tk.Frame(panel,height=1,bg=LINE).pack(fill='x',pady=5)
        text(panel,'本版调整' if side=='B' else '审片意见',INK,17,fill='x',pady=7).configure(font=(FONT,-17,'bold'))
        self.mark=None
        if side=='A':
            controls=row(panel)
            self.mark_btn=btn(controls,'设区间起点',self.begin)
            btn(controls,'清除起点',lambda:self.begin(True))
            self.marker=text(controls,'点批注',MINT,14,side='left')
            field=Surface(panel,edge='#dcddea',pad=10,radius=10)
            field.pack(fill='x',pady=9)
            self.note=ComposerText(field.inner)
            self.note.configure(height=2,font=(FONT,-14))
            self.note.pack(fill='x')
            self.note.bind('<Return>',lambda _:self.add() or 'break')
            self.note.bind('<Shift-Return>',self.newline)
            actions=row(panel)
            self.add_btn=btn(actions,'记下意见',self.add)
            btn(actions,'移除所选',self.remove)
            self.batch_btn=btn(actions,'提交整批意见',self.submit,True)
            self.batch_btn.pack_configure(side='right',padx=0)
        self.box=listing(panel,5)
        self.notes()
        self.box.bind('<Double-Button-1>',self.locate)
        self.summary=text(panel,'',MUTED,14)
        self.summary.configure(wraplength=396)
        if side=='B':
            self.summary.configure(text='\n\n'.join(t.splitlines()[0] for t in d['B']['details'][:3]))
            self.say('双击意见定位。切换 A / B 保持当前帧，继续修改请回到 A。')
        else:
            self.summary.configure(text='在当前帧记下意见，或设定起点后拖到结束帧。可试「固定近景」「慢慢推近」。')
            self.say('Enter 记下意见    ·    双击意见定位    ·    确认整批修改后生成 B')

    def compare_script(self):
        origin = self.session.data['origin']
        win = tk.Toplevel(self.root,bg=BG)
        win.title('脚本与实剪   /   '+origin['outline']['preset'])
        win.transient(self.root)
        win.grab_set()
        pane = row(win,padx=18,pady=14)
        text(pane,'点秒数，从接点前一秒开始复看',MINT,18)
        text(pane,'声音为粗剪接点两侧各至多 100 ms 的单声道 RMS，仅提示复听。',MUTED,14,fill='x',pady=6)
        def jump(at):
            win.destroy()
            self.monitor.seek(max(0,at-30))
            self.monitor.play()
        self.jump_buttons = []
        for r in montage.review_rows(origin):
            line = row(pane,PANEL,pady=3)
            self.jump_buttons.append(btn(line,f'{r["role"]}  {r["frame"]/30:.2f} 秒',
                                         lambda at=r['frame']:jump(at)))
            detail = (f'{r["intent"][:35]}   {r["sound"]}\n原片 {r["source"]/30:.2f} 秒  '
                      f'「{r["quote"][:24]}」\n{r["watch"]}')
            text(line,detail,INK,14,side='left',padx=8,pady=4)
        if origin['missing']:
            text(pane,'未选入  '+'、'.join(origin['missing']),GOLD,14)

    def audition(self):
        session = self.session
        side = session.data['selected']
        a = self.monitor.frame.get()
        b = min(session.data['frames'],a+180)
        def preview():
            session.verify(side)
            src = media.inspect(session.path(side))
            timeline = [dict(start=0,end=src['frames'],clip=dict(source=0,a=0,b=src['frames']))]
            segment = media.preview([src],timeline,a,b,session.data[side]['sha'])
            media.play(segment,src)
        self.work('播放所选版本的原声区间   /   Esc 关闭',preview,
                  lambda _:self.say(f'{side}   ·   {a/30:.2f}–{b/30:.2f} 秒'))

    def switch(self,side):
        at = self.monitor.frame.get()
        self.session.select(side)
        self.show_version(at)

    def notes(self):
        d = self.session.data
        comments = d['notes'] if d['selected']=='A' else d['B']['notes']
        self.box.delete(0,'end')
        for n in comments:
            self.box.insert('end',f' {n["shot"]}   {n["start"]/30:.2f}–{n["end"]/30:.2f}   {n["text"]}')

    def locate(self,event):
        d = self.session.data
        comments = d['notes'] if d['selected']=='A' else d['B']['notes']
        if self.box.curselection():
            self.monitor.seek(comments[self.box.curselection()[0]]['frame'])

    def begin(self,reset=False):
        self.mark = None if reset else self.monitor.frame.get()
        self.marker.configure(text='点批注' if reset else f'从 {self.mark/30:.2f} 秒开始')

    def add(self):
        self.monitor.stop()
        end = self.monitor.frame.get()
        start = end if self.mark is None else self.mark
        self.session.add(start,' '.join(self.note.get().split()),None if self.mark is None else end+1)
        fill(self.note,'')
        self.begin(True)
        self.notes()
        self.say('已保存意见。双击列表可定位，全部记好后再提交。')

    def remove(self):
        check(self.session.data['selected']=='A' and self.box.curselection(),'请选择 A 版待处理意见')
        notes = self.session.data['notes'].copy()
        notes.pop(self.box.curselection()[0])
        self.session.save(notes=notes)
        self.notes()

    def submit(self):
        check(not self.note.get().strip(),'还有没记下的意见')
        n = len(self.session.data['notes'])
        check(n,'请先记下意见')
        if self.authorize(1,'本批意见与对应的抽样数值'):
            self.work('检查时间点、冲突和构图余量',lambda:self.session.plan(True),self.confirm)

    def confirm(self,details):
        desc = '\n\n'.join(details)
        if messagebox.askokcancel('整批返工   /   本机合成',desc+'\n\n保留 A 与原声，确认生成 B？',parent=self.root):
            at = self.monitor.frame.get()
            self.work('制作 B 版   /   复用未修改镜头',lambda:self.session.confirm(self.messages.put),
                      lambda _:self.review(self.session,at))
        else:
            self.say('已保留意见，未制作 B。')

    def export(self):
        side = self.session.data['selected']
        path = fd.asksaveasfilename(defaultextension='.mp4',initialfile=side+'.mp4',filetypes=[('选定版','*.mp4')])
        if path:
            self.work('核对所选版本并解码导出文件',lambda:self.session.export(path),
                      lambda p:self.say(f'已导出 {side}   ·   {p}'))

    def advanced(self):
        if self.busy:
            return
        win = tk.Toplevel(self.root)
        win.title('高级   /   工具与工作流')
        win.configure(bg=BG)
        line = row(win,padx=18,pady=15)
        def desk():
            win.destroy()
            ui = Desk(tk.Toplevel(self.root))
            if self.session:
                path = self.session.path(self.session.data['selected'],'.jjcut')
                def load(p):
                    p.path = p.stamp = None
                    ui.project = p
                    ui.refresh('已复制所选工程。运镜由审片页或达芬奇合成，修改请另存。')
                ui.task('核对时间线',lambda:Project.open(path),load)
        from .runtime_check import panel
        btn(line,'环境与依赖',lambda:panel(win))
        btn(line,'时间线与达芬奇 MCP',desk)
        btn(line,'审片 Skill',lambda:os.startfile(media.BASE/'resolve/审片技能.md'))
        line = row(win,padx=18,pady=12)
        text(line,'DeepSeek Flash',MINT,14,side='left')
        secret = entry(line,width=24,side='left',padx=5)
        secret.configure(show='*')
        def remember():
            deepseek_text.remember(secret.get().strip())
            secret.delete(0,'end')
            self.say('密钥已保存到 Windows 凭据管理器。')
        btn(line,'保存密钥',remember)
        text(win,'  仅发送确认过的文本与抽样数值。配音与合成在本机完成。',MUTED,14)
        if self.session:
            line = row(win,padx=18,pady=14)
            btn(line,'会话记录',lambda:os.startfile(self.session.folder))
            origin = self.session.data['origin']
            if re.fullmatch('[a-f0-9]{64}',str(origin.get('run',''))):
                btn(line,'制作工作流',lambda:os.startfile(studio.ROOT/'producer/runs'/origin['run']))
            if 'B' in self.session.data:
                def send():
                    win.destroy()
                    self.work('复制独立交接资料，不安装菜单',self.session.handoff,
                              lambda p:self.say('已生成交接资料，未运行达芬奇   ·   '+str(p)))
                self.handoff_btn = btn(line,'生成独立 Resolve 任务',send)


def main():
    root = tk.Tk()
    app = Dialogue(root)
    if sys.argv[1:2]==['--accept']:
        from check_dialogue_review import exercise
        exercise(app,sys.argv[2:])
        return
    if sys.argv[1:2]==['--session']:
        app.restore(Path(sys.argv[2]))
    root.mainloop()


if __name__=='__main__':
    main()
