"""Windows environment diagnostics. This module and the standalone server use only stdlib."""
import argparse,ast,json,os,re,secrets,subprocess,sys,threading,webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .runtime_bins import pair
from .paths import KOKORO
HERE=Path(__file__).resolve().parent
HOST='127.0.0.1'
LOCK=threading.Lock()
HELPER=None
LINKS={'python':'https://www.python.org/downloads/windows/',
       'ffmpeg':'https://ffmpeg.org/download.html','resolve':'https://www.blackmagicdesign.com/cn/products/davinciresolve'}
def run(cmd,timeout=12):
    p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
        timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),cwd=HERE.parent)
    if p.returncode:raise ValueError('检测进程退出码 '+str(p.returncode))
    return p.stdout.decode('utf8','replace').strip()
def literal(path,name):
    tree=ast.parse(path.read_text('utf-8-sig'))
    for node in tree.body:
        if isinstance(node,ast.Assign) and getattr(node.targets[0],'id',None)==name:return ast.literal_eval(node.value)
    raise ValueError(name)
def winget():
    base=os.getenv('LOCALAPPDATA')
    if not base:return None
    exe=Path(base)/'Microsoft/WindowsApps/winget.exe'
    return exe if exe.is_file() else None
def ffmpeg():
    ff,probe,source=pair()
    if not ff:return False,'找不到 FFmpeg','需要同一目录下的 ffmpeg.exe 和 ffprobe.exe。'
    if not probe.is_file():return False,'缺 FFprobe',str(ff)
    versions=[]
    for path in (ff,probe):
        banner=run([path,'-version']).splitlines()[0].split()
        if banner[:2]!=[path.stem.lower(),'version']:raise ValueError('版本无法确认')
        versions.append(banner[2])
    filters=run([ff,'-hide_banner','-filters'])
    encoders=run([ff,'-hide_banner','-encoders'])
    missing=[k for k in ('ass','scale','loudnorm','swaprect','libx264','aac')
             if not re.search(r'^\s*\S+\s+'+k+r'\s',encoders if k in ('libx264','aac') else filters,re.M)]
    if missing:return False,'缺少 '+', '.join(missing),str(ff)
    if len(set(versions))!=1:return False,'工具版本不一致',str(ff)
    return True,versions[0]+' · 6 项能力通过',source+' · '+str(ff)
def resolve():
    paths=[Path('D:/DevelopmentTools/DaVinci/Resolve.exe'),Path(os.getenv('ProgramFiles','C:/Program Files'))/'Blackmagic Design/DaVinci Resolve/Resolve.exe']
    ps=Path(os.getenv('SystemRoot','C:/Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
    if not paths[0].is_file() and ps.is_file():
        # Read only the exact manufacturer shortcut. Never follow a shortcut by launching it.
        script=r"""[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$w=New-Object -ComObject WScript.Shell
foreach($base in @('CommonPrograms','Programs')){
  $lnk=Join-Path ([Environment]::GetFolderPath($base)) 'Blackmagic Design\DaVinci Resolve\DaVinci Resolve.lnk'
  if(Test-Path -LiteralPath $lnk){$w.CreateShortcut($lnk).TargetPath}
}"""
        paths.extend(Path(s) for s in run([ps,'-NoProfile','-NonInteractive','-Command',script]).splitlines() if s)
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Blackmagic Design\DaVinci Resolve') as k:
            version=str(winreg.QueryValueEx(k,'Version')[0])
    except OSError:version=''
    for p in paths:
        if p.is_absolute() and not str(p).startswith('\\\\') and p.name.lower()=='resolve.exe' and p.is_file():
            return True,(version or '已找到')+' · 未启动',str(p)
    return False,'仅有注册信息' if version else '未定位安装目录','可手动下载安装。缺少它仍可制作预览片。'
def packages():
    cmd='import numpy,scipy,PIL;from scipy.signal import resample_poly;from PIL import ImageFont;print(numpy.__version__,scipy.__version__,PIL.__version__)'
    versions=run([sys.executable,'-B','-P','-c',cmd]).splitlines()[-1].split()
    return True,' · '.join(versions),'依次为 NumPy、SciPy、Pillow'
def fonts():
    names=literal(HERE/'nocturne.py','FILES')
    missing=[f for f in names if not (Path('C:/Windows/Fonts')/f).is_file()]
    if missing:return False,'缺少字体文件','、'.join(missing)
    return True,str(len(names))+' 个字体文件','Georgia、微软雅黑、Arial · 未核实对外使用权'
def voice():
    root=Path(os.getenv('SPECT_MODELS') or KOKORO)
    parts=['kokoro-v1.0.int8.onnx','voices-v1.0.bin','kokoro_onnx/config.json']
    missing=[s for s in parts if not (root/s).is_file() or (root/s).stat().st_size==0]
    if missing:return False,'模型文件不齐','、'.join(missing)
    json.loads((root/parts[-1]).read_bytes())
    # Verify the same local runtime used by the speech provider without playing or generating speech.
    cmd='import sys,numpy;sys.path.insert(0,sys.argv[1]);import onnxruntime as ort;print(ort.__version__)'
    ver=run([sys.executable,'-B','-P','-c',cmd,str(root)]).splitlines()[-1]
    return True,'ONNX Runtime '+ver+' · 3 份文件',str(root)
def core():
    return sys.version_info>=(3,11) and os.name=='nt',sys.version.split()[0],sys.executable
CHECKS=[
 ('python','Python','启动与任务管理','基础',core,'请使用 Windows 下的 Python 3.11 或更高版本。'),
 ('packages','图像与音频库','画面渲染、重采样','基础',packages,'请检查当前 Python 环境的 numpy、scipy、Pillow 安装。'),
 ('ffmpeg','FFmpeg 与 FFprobe','编码、字幕、响度与验片','制作',ffmpeg,'请安装完整构建并重开工作台，确保两个程序在同一目录。'),
 ('fonts','排版字体','中英文字幕与动效','制作',fonts,'请通过系统字体设置补齐项目指定的字体。'),
 ('voice','Kokoro 英文配音','本地语音合成','制作',voice,'检查 SPECT_MODELS 目录、模型文件与 onnxruntime。'),
 ('resolve','DaVinci Resolve','工程交接与精剪','选用',resolve,'请从官网下载并手动安装。安装完成后重新检测。')]
def inspect():
    rows=[]
    for key,title,use,group,fn,helptext in CHECKS:
        try:ok,version,detail=fn()
        except subprocess.TimeoutExpired:ok,version,detail=False,'检测超时','请重试并检查进程可用性。'
        except (OSError,ValueError,IndexError,TypeError,ImportError,SyntaxError,subprocess.SubprocessError) as e:
            ok,version,detail=False,'无法验证',str(e)[:140]
        rows.append(dict(id=key,title=title,use=use,group=group,ok=ok,version=version,detail=detail,
            help='' if ok else helptext,link=LINKS.get(key),install=key=='ffmpeg' and not ok and winget() is not None and pair()[0] is None))
    return dict(rows=rows,ready=all(x['ok'] for x in rows if x['group']!='选用'),passed=sum(x['ok'] for x in rows))
def assist():
    global HELPER
    with LOCK:
        if HELPER is not None and HELPER.poll() is None:raise ValueError('安装助手已打开')
        if pair()[0] is not None or not winget():raise ValueError('已找到 FFmpeg 或本机缺少 WinGet，请重新检测')
        HELPER=subprocess.Popen([sys.executable,'-I','-B',str(HERE/'setup_ffmpeg.py')],
            creationflags=subprocess.CREATE_NEW_CONSOLE,cwd=HERE)
    return dict(message='请在本机窗口确认或取消。安装完成后请重启工作台再检测。')
class Settings:
    def settings(self,token):
        if self.path not in ('/settings','/api/environment','/api/setup-ffmpeg'):return False
        origin='http://'+self.host()
        code=200
        html=self.path=='/settings' and self.command=='GET'
        if self.headers.get('Host')!=self.host():html=False;code=403;out={}
        elif html:
            out=(HERE/'settings.html').read_text('utf-8-sig').replace('__TOKEN__',token)
        elif self.command!='POST':code=405;out={}
        elif (self.headers.get('Origin')!=origin or self.headers.get('X-P2-Token')!=token
            or self.headers.get_content_type()!='application/json'):code=403;out={}
        else:
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=80:raise ValueError('请求大小错误')
                body=json.loads(self.rfile.read(n))
                if self.path=='/api/environment' and body=={}:
                    if not LOCK.acquire(False):raise ValueError('已有检查正在运行')
                    try:out=inspect()
                    finally:LOCK.release()
                elif self.path=='/api/setup-ffmpeg' and body=={'confirm':'Gyan.FFmpeg'}:out=assist()
                else:raise ValueError('请求不受支持')
            except (ValueError,OSError) as exc:code=400;out=dict(error=str(exc)[:140])
        raw=(out if html else json.dumps(out,ensure_ascii=False)).encode('utf8')
        self.send_response(code)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'nonce-"+token+"'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers();self.wfile.write(raw)
        return True
def serve(port):
    token=secrets.token_hex(24)
    class Handler(Settings,BaseHTTPRequestHandler):
        def host(self):return f'{HOST}:{self.server.server_port}'
        def log_message(self,*_):pass
        def do_GET(self):
            if not self.settings(token):self.send_error(404)
        do_POST=do_GET
    return ThreadingHTTPServer((HOST,port),Handler)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--open',action='store_true')
    args=ap.parse_args()
    with serve(0) as server:
        url=f'http://{HOST}:{server.server_port}/settings'
        print(url,flush=True)
        if args.open:webbrowser.open(url)
        server.serve_forever()
