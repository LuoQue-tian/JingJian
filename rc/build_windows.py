"""Rebuild on Windows x64 with Python 3.11, Tk and PyInstaller 6.20.0 installed."""
from pathlib import Path
import sys,shutil,subprocess,os
from tempfile import TemporaryDirectory

root=Path(__file__).resolve().parents[1]
dest=root/'release'/'JingJian-local'
if dest.exists():raise SystemExit('Archive your earlier release/JingJian-local before rebuilding.')
if sys.platform!='win32':raise SystemExit('Windows x64 required')
def tool(name):
    local=root/'rc/tools'/(name+'.exe')
    p=local if local.is_file() else shutil.which(name)
    if not p:raise SystemExit('Missing '+name+'.exe; use a full FFmpeg distribution.')
    return p
binaries=[tool(name) for name in ['ffmpeg','ffprobe','ffplay']]
with TemporaryDirectory() as temp:
    wd=Path(temp)
    libs=Path(sys.prefix)/'Library/bin'
    env=dict(os.environ)
    env['PATH']=str(libs)+os.pathsep+env['PATH']
    subprocess.run([sys.executable,'-m','PyInstaller','--onedir','--windowed','--noupx','--name','JingJian',
                    '--distpath',wd/'dist','--workpath',wd/'obj','--specpath',wd,'--paths',root,
                    root/'run_editor.py'],cwd=root,env=env,check=True)
    app=wd/'dist/JingJian'
    for name in ['libbz2.dll','libssl-3-x64.dll','ffi-8.dll','tk86t.dll','tcl86t.dll','zlib1.dll',
                 'libcrypto-3-x64.dll','liblzma.dll']:
        dst=app/'_internal'/name
        if (libs/name).is_file() and not dst.exists():shutil.copyfile(libs/name,dst)
    subprocess.run([sys.executable,'-m','PyInstaller','--onedir','--console','--noupx','--name','JingJianMCP',
                    '--distpath',wd/'dist','--workpath',wd/'obj','--specpath',wd,'--paths',root,
                    root/'run_mcp.py'],cwd=root,env=env,check=True)
    shutil.copytree(wd/'dist/JingJianMCP',app/'mcp')
    for name in ('libbz2.dll','libssl-3-x64.dll','ffi-8.dll','zlib1.dll','libcrypto-3-x64.dll','liblzma.dll'):
        extra=app/'mcp/_internal'/name
        if (libs/name).is_file() and not extra.exists():shutil.copyfile(libs/name,extra)
    (app/'tools').mkdir()
    for b in binaries:shutil.copy2(b,app/'tools')
    for folder in ('demo','licenses','screens','resolve'):shutil.copytree(root/'rc'/folder,app/folder)
    for doc in ('README.md','THIRD_PARTY.md','RELEASE_CHECKLIST.md'):
        (app/doc).write_text((root/doc).read_text('utf8').replace('rc/screens/','screens/').replace('rc/licenses/','licenses/').replace('rc/resolve/','resolve/'),encoding='utf8')
    shutil.copytree(app,dest)
print(dest/'JingJian.exe')
