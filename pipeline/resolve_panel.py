"""Resolve skills in the existing workbench."""
import tkinter as tk
from tkinter import messagebox
from tkinter.scrolledtext import ScrolledText
from . import resolve_client as client
from . import resolve_link as link
from .desk_widgets import BG,INK,MINT,MUTED,PANEL


def report(d):
    if d.get('state')=='stopped':return '本次会话已断开。下次从达芬奇脚本菜单重新连接。'
    live=d['mode']=='live'
    header=('实时回执    Resolve '+d['version'] if live else '离线示例    历史 OTIO 摘要，未查询达芬奇')
    lines=[header,f"{d['project']}    /    {d['timeline']}    ·    {d['video']} 视频轨    {d['audio']} 音轨    ·    {d['frames']} 帧"]
    if live:lines.append(f"播放头    {d['timecode']}    ·    相对第 {d['frame']} 帧（从 0 计）")
    if 'audit' in d:
        a=d['audit']
        if a.get('scope')=='V1/A1':lines.append('仅核对 V1/A1 对齐，未比对源文件与实际画面。')
        lines.extend(['',f"分轨核对    {'通过' if a['passed'] else '待处理'}    ·    {a['checked']} 个片段"])
        lines.extend('⚠  '+s for s in a['issues'])
        lines.append('检查启用状态、源入点和切点，不判断实际画面与声音质量。')
    if 'shots' in d:
        lines.extend(['','运镜标记    /    入点至末帧'])
        for s in d['shots']:
            move={'push':'推近','pull':'拉远','still':'固定','focus':'放大'}.get(s.get('motion'),'缺少标记')
            zoom=str(s['zoom'])+'%' if 'zoom' in s else ''
            lines.append(f"第 {s['index']} 镜      {s['a']} – {s['b']-1} 帧      {move}  {zoom}")
    if 'jobs' in d:
        lines.extend(['','正在渲染' if d['rendering'] else '当前未在渲染'])
        if d['jobs']:
            j=d['jobs'][0]
            pct=str(j['percent'])+'%' if j['percent']>=0 else '进度未知'
            lines.append(f"队列末项    {j['status']}   {pct}    ·    共 {d['job_count']} 项，成片需另验")
        else:lines.append('暂无可核实的作业记录')
    return '\n'.join(lines)


def show(desk):
    from .cut_desk import text,btn,row,entry,FONT
    existing=getattr(desk,'resolve_window',None)
    if existing and existing.winfo_exists():
        existing.lift()
        return
    w=desk.resolve_window=tk.Toplevel(desk.root,bg=BG)
    w.title('镜间  /  达芬奇 MCP')
    w.geometry('766x590')
    w.minsize(730,510)
    head=row(w,padx=20,pady=(18,4))
    text(head,'达芬奇  /  审片助手',MINT,21,side='left')
    text(head,'本地 MCP    ·    不修改剪辑',MUTED,14,side='right')
    text(w,'在达芬奇打开镜间工程的 B_Review，点「工作区 → 脚本 → JingJian MCP」。',INK,14,anchor='w',padx=20)
    text(w,'每次会话启动一次即可。空闲约 30 分钟后需重新连接。',MUTED,13,anchor='w',padx=20,pady=(4,10))
    bar=row(w,padx=20,pady=5)
    prompt=row(w,padx=20,pady=5)
    foot=row(w,padx=20,pady=(6,14),side='bottom')
    output=ScrolledText(w,relief='flat',bg=PANEL,fg=INK,wrap='word',padx=16,pady=12,
                        font=(FONT,-15),spacing3=3,width=30,height=8)
    output.pack(fill='both',expand=True,padx=20,pady=9)
    def write(value):
        if not w.winfo_exists():return
        output.configure(state='normal')
        output.delete('1.0','end')
        output.insert('1.0',value)
        output.configure(state='disabled')
    def run(command):
        if desk.busy:return
        try:name,args=client.intent(command)
        except ValueError as exc:return write(str(exc))
        write('正在调用本机 MCP 服务…')
        def action():
            try:return report(client.call(name,args))
            except (OSError,ValueError) as e:return '本次操作未确认\n\n'+str(e)
        desk.task('审片助手',action,write)
    def install():
        if desk.busy:return
        if messagebox.askokcancel('安装到个人脚本菜单','只添加或更新 JingJian MCP.lua。连接时会在本机镜间目录生成 OTIO 快照，含媒体路径。继续吗？',parent=w):
            desk.task('安装桥接',link.install,lambda p:write('已安装\n'+p+'\n\n'+link.START))
    for name in ('审片自检','检查连接','核对分轨','镜头清单','渲染进度'):
        btn(bar,name,lambda n=name:run(n),name=='审片自检')
    btn(bar,'离线示例',lambda:run('离线示例')).pack_configure(side='right')
    btn(prompt,'执行指令',lambda:run(cmd.get())).pack_configure(side='right',padx=(8,6))
    cmd=entry(prompt,'跳到第二镜末尾',side='left',fill='x',expand=True)
    cmd.bind('<Return>',lambda e:run(cmd.get()))
    btn(foot,'安装或更新菜单',install)
    btn(foot,'核对单轨',lambda:run('核对单轨'))
    btn(foot,'断开连接',lambda:run('断开连接'))
    text(foot,'固定中文指令    ·    无需密钥',MUTED,13,side='right')
    write('先点「审片自检」核对分轨、镜头和渲染记录。\n\n想先体验？点「离线示例」，无需打开达芬奇。\n\n定位支持第 1 至 64 镜的开头、中间或末尾。\n例如「跳到第3镜开头」。定位会移动达芬奇剪辑页的播放头。')
