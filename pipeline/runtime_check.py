"""Read-only Windows diagnostics for the desktop. No network, paid calls or installers."""
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import webbrowser

from . import environment as env, paths, deepseek_text


def python_check(code):
    return env.run([sys.executable, '-B', '-P', '-c',
                    'import sys;sys.path.insert(0,sys.argv[1]);' + code,
                    str(paths.PYTHON_LIBS)], timeout=30).splitlines()[-1]


def credential():
    ok = deepseek_text.valid_key(deepseek_text.saved_key())
    return ok, '凭据格式可用' if ok else '待配置', '仅检查本地格式。未联网，未验证模型权限或余额。'


def ffplay():
    ff, _, _ = env.pair()
    if not ff or not ff.with_name('ffplay.exe').is_file():
        return False, '缺少 FFplay', '请安装包含三个程序的完整构建'
    path = ff.with_name('ffplay.exe')
    return True, env.run([path, '-version']).split()[2], str(path)


def blender():
    file = next(iter(sorted((paths.TOOLS/'Blender').glob('blender-*/blender.exe'), reverse=True)), None)
    file = file or shutil.which('blender.exe')
    if not file:
        return False, '未安装', str(paths.TOOLS/'Blender')
    return True, env.run([file, '--version']).splitlines()[0], str(file)


def web():
    node = shutil.which('node')
    if not node:
        return False, '缺少 Node.js', 'https://nodejs.org/'
    code = """const req=require('module').createRequire(process.argv[1]);
    const url=require('node:url');req('playwright-core');
    import(url.pathToFileURL(require('node:path').join(require('node:path').dirname(process.argv[1]),'node_modules/three/build/three.module.js'))).then(t=>
    console.log(process.version+' / Three r'+t.REVISION+' / '+req('playwright-core/package.json').version))"""
    version = env.run([node, '-e', code, paths.WEB/'entry.cjs'])
    return True, version, f'{node}  ·  {paths.WEB}  ·  仅模块加载，未启动浏览器'


def driver():
    ok, _, path = env.resolve()
    if not ok:
        return False, '未找到 Resolve', path
    dll = Path(path).parent/'fusionscript.dll'
    mod = Path(os.getenv('PROGRAMDATA', 'C:/ProgramData'))/'Blackmagic Design/DaVinci Resolve/Support/Developer/Scripting/Modules/DaVinciResolveScript.py'
    found = dll.is_file() and mod.is_file() and (dll.parent/'FusionPage.dll').is_file()
    return found, '接口文件齐全' if found else '检查脚本接口', f'{dll}\n{mod}\n未连接工程，未验证实时控制。'


def speech(kind):
    tts = kind == 'tts'
    root = paths.PYTHON_LIBS / ('vits-melo-tts-zh_en' if tts else 'sherpa-onnx-paraformer-zh-small-2024-03-09')
    files = ['model.onnx', 'lexicon.txt', 'tokens.txt', 'phone.fst', 'date.fst', 'number.fst', 'new_heteronym.fst'] if tts else ['model.int8.onnx', 'tokens.txt']
    missing = [p for p in files if not (root/p).is_file() or not (root/p).stat().st_size]
    if missing:
        return False, '缺少模型', str(root)+'\n'+'、'.join(missing)
    return True, python_check('import sherpa_onnx as s;print(s.__version__)')+' · 文件齐全', str(root)


def gl():
    version = python_check("import moderngl as g;c=g.create_standalone_context(require=330);print(c.info['GL_RENDERER']);c.release()")
    return True, version, str(paths.PYTHON_LIBS)


def fixtures():
    files = [paths.DEMO/'Field.mp4', paths.DEMO/'Field.srt', paths.ASSETS/'catalog.json', paths.LESSONS/'demo.json']
    missing = [f for f in files if not f.is_file()]
    return not missing, '可用' if not missing else '缺少样例', '\n'.join(map(str,missing or files))


def inspect():
    ff = 'winget install --id Gyan.FFmpeg -e'
    resolve = env.LINKS['resolve']
    sherpa = 'https://k2-fsa.github.io/sherpa/onnx/'
    rows = []
    def add(name, use, probe, help='', url=''):
        try:
            ok, status, detail = probe()
        except Exception as exc:
            ok, status, detail = False, '检查失败', str(exc)[:200]
        rows.append(dict(name=name, use=use, ok=bool(ok), status=status, detail=detail, command=help, link=url))
    add('Python / Tk', '工作台', env.core, 'winget install -e --id Python.Python.3.11', env.LINKS['python'])
    add('NumPy / SciPy / Pillow', '音画处理', env.packages, 'python -m pip install -r requirements.txt','https://pypi.org/')
    add('FFmpeg / FFprobe', '编码与验片', env.ffmpeg, ff, env.LINKS['ffmpeg'])
    add('FFplay', '本机播放', ffplay, ff, env.LINKS['ffmpeg'])
    add('中英文字体', '字幕排版', env.fonts, 'Start-Process ms-settings:fonts')
    add('DeepSeek Flash', '脚本与反馈', credential, '', 'https://platform.deepseek.com/')
    add('ModernGL / GLSL', '程序动画', gl, f'python -m pip install --target "{paths.PYTHON_LIBS}" moderngl==5.13.0')
    for kind, title, purpose in [('tts','MeloTTS','中文配音'),('asr','Paraformer','离线听写')]:
        add(title, purpose, lambda: speech(kind), f'python -m pip install --target "{paths.PYTHON_LIBS}" sherpa-onnx==2.0.4', sherpa)
    add('Kokoro', '英文配音', env.voice, '', 'https://github.com/thewh1teagle/kokoro-onnx')
    add('Blender', '可选三维工具', blender, f'.\\scripts\\install-blender.ps1 -Tools "{paths.TOOLS}"' ,'https://www.blender.org/download/')
    add('Three.js / Playwright', '可选图形库', web, f'npm.cmd install --prefix "{paths.WEB}" --ignore-scripts three@0.188.0 playwright-core@1.66.1','https://nodejs.org/')
    add('DaVinci Resolve', '工程交接', env.resolve, '', resolve)
    add('Fusion / Resolve API', '脚本接口', driver, '', resolve)
    add('本地示例与素材', '短课与试剪', fixtures, 'Get-Content .\\runtime.local.json')
    return rows


def panel(parent=None):
    import tkinter as tk
    from tkinter import ttk
    win = tk.Toplevel(parent) if parent else tk.Tk()
    win.title('镜间  ·  环境与依赖')
    win.geometry('900x680')
    win.minsize(720, 560)
    box = ttk.Frame(win, padding=18)
    box.pack(fill='both', expand=True)
    top = ttk.Frame(box)
    top.pack(fill='x', pady=(0,10))
    state = tk.StringVar(win)
    ttk.Label(top, textvariable=state, font=('Microsoft YaHei UI',12,'bold')).pack(side='left')
    table = ttk.Treeview(box, columns=('name','use','status'), show='headings', height=15)
    for key,title,width in [('name','工具',205),('use','用途',125),('status','本机检查',355)]:
        table.heading(key, text=title, anchor='w')
        table.column(key, width=width, minwidth=90)
    table.tag_configure('missing', foreground='#ae5100')
    table.pack(fill='both',expand=True)
    details = tk.Text(box, height=7, font=('Microsoft YaHei UI',10), relief='flat', padx=10, pady=8, wrap='word')
    details.pack(fill='x', pady=10)
    bar = ttk.Frame(box)
    bar.pack(fill='x')
    ttk.Label(bar,text='仅检查本机  ·  复制命令不会执行安装').pack(side='left')
    answers = queue.Queue()
    rows = []
    def selected():
        return rows[int(table.selection()[0])] if table.selection() else {}
    def copy():
        cmd = selected().get('command')
        if cmd:
            win.clipboard_clear()
            win.clipboard_append(cmd)
            copy_btn.configure(text='已复制')
    def show(event=None):
        item = selected()
        cmd = item.get('command','')
        copy_btn.configure(text='复制命令',state='normal' if cmd else 'disabled')
        site.configure(state='normal' if item.get('link') else 'disabled')
        details.configure(state='normal')
        details.delete('1.0','end')
        details.insert('1.0',item.get('detail','')+('\n\n'+cmd if cmd else ''))
        details.configure(state='disabled')
    def poll():
        try:
            rows.extend(answers.get_nowait())
        except queue.Empty:
            win.after(120, poll)
            return
        for i,r in enumerate(rows):
            table.insert('', 'end', iid=str(i), values=(r['name'],r['use'],r['status']),tags=() if r['ok'] else ('missing',))
        state.set(f"环境与依赖     {sum(r['ok'] for r in rows)} / {len(rows)} 项通过")
        table.selection_set(str(next((i for i,r in enumerate(rows) if not r['ok']),0)))
        table.see(table.selection()[0])
        retry.configure(state='normal')
    def scan():
        retry.configure(state='disabled')
        state.set('正在检查本机环境…')
        table.delete(*table.get_children())
        rows.clear()
        show()
        threading.Thread(target=lambda:answers.put(inspect()),daemon=True).start()
        win.after(100, poll)
    retry = ttk.Button(top,text='重新检查',command=scan)
    retry.pack(side='right')
    site = ttk.Button(bar,text='打开官网',command=lambda:webbrowser.open(selected()['link']))
    site.pack(side='right')
    copy_btn = ttk.Button(bar,text='复制命令',command=copy)
    copy_btn.pack(side='right',padx=10)
    table.bind('<<TreeviewSelect>>',show)
    scan()
    if parent is None:
        win.mainloop()
    return win


if __name__ == '__main__':
    if '--json' in sys.argv:
        print(json.dumps(inspect(), ensure_ascii=False, indent=2))
    else:
        panel()
