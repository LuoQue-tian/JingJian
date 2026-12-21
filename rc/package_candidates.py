"""Make two local, explicit release candidates. Does not invoke git or any network service."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import shutil, json, hashlib, re

root=Path(__file__).resolve().parents[1]
release=root/'release'
win=release/'JingJian-0.1.0-rc1-win64'
source=release/'JingJian-0.1.0-rc1-source'
source.mkdir()
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def add(path):
    out=source/path
    out.parent.mkdir(exist_ok=True,parents=True)
    shutil.copy2(root/path,out)

for path in ['run_editor.py','check_portable.py','check_export.py','启动剪辑台.cmd',
             'rc/build_windows.py','rc/make_demo.py','pipeline/desk_core.py','pipeline/desk_widgets.py',
             'pipeline/cut_desk.py','pipeline/cut_media.py','pipeline/cut_project.py','pipeline/test_cuts.py']:
    add(path)
for folder in ['demo','screens','licenses']:
    for src in (root/'rc'/folder).iterdir():
        if src.is_file():add(src.relative_to(root))
    if folder!='demo':shutil.copytree(root/'rc'/folder,win/folder)
for doc in ('README.md','THIRD_PARTY.md','RELEASE_CHECKLIST.md'):
    add(doc)
    (win/doc).write_text((root/doc).read_text('utf8').replace('rc/screens/','screens/').replace('rc/licenses/','licenses/'),encoding='utf8')
(source/'.gitignore').write_text('__pycache__/\n*.pyc\n*.jjcut\nrc/tools/\nrelease/\nReview-*/\n',encoding='utf8')
(win/'先读我.txt').write_text('完整解压后双击 JingJian.exe。点左下「试剪双片示例」，再点「查看修改」和「确认应用」。\n点左下「试剪 11 分钟素材」后点右侧「查找片段」，可试主题粗剪。\n详细说明见 README.md。当前仅供本地验收。',encoding='utf-8-sig')
summary={}
for folder in (source,win):
    files=sorted(p for p in folder.rglob('*') if p.is_file())
    for p in files:
        assert not p.is_symlink() and p.suffix.lower() not in ('.jjcut','.log','.env','.pem','.pfx')
        if folder==source:
            assert p.suffix.lower() not in ('.dll','.exe','.pyd')
            if p.suffix.lower() not in ('.mp4','.png'):
                txt=p.read_text('utf8',errors='ignore')
                assert not re.search(r'(?i)sk-[A-Za-z0-9_-]{16,}|[c-d]:[\\/](?:users|aiworkspace)[\\/]',txt),p.name
    for doc in folder.glob('*.md'):
        for ref in re.findall(r'\]\(([^)]+)\)',doc.read_text('utf8')):
            assert (folder/ref).is_file(),ref
    dest=folder.with_suffix('.zip') if '.' not in folder.name else release/(folder.name+'.zip')
    with ZipFile(dest,'x',compression=ZIP_DEFLATED,compresslevel=1) as z:
        for path in files:z.write(path,path.relative_to(release))
    with ZipFile(dest) as z:assert z.testzip() is None and len(z.namelist())==len(files)
    summary[dest.name]=dict(bytes=dest.stat().st_size,sha256=sha(dest),count=len(files))
    print(dest.name,summary[dest.name],flush=True)
(release/'SHA256SUMS.txt').write_text(''.join(v['sha256']+'  '+k+'\n' for k,v in summary.items()),encoding='utf8')
(root/'docs/video-agent/v01/packages.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
