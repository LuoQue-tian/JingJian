"""Bundle an already built local review app without project state."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import re,json,hashlib,shutil,sys

root=Path(__file__).resolve().parents[1]
folder=root/'release'/('JingJian-local' if len(sys.argv)==1 else sys.argv[1])
if folder.resolve().parent!=(root/'release').resolve():raise SystemExit('Expected release directory')
for name in ('JingJian.exe','mcp/JingJianMCP.exe','licenses/resolve-mcp-MIT.txt','resolve/JingJian MCP.lua'):
    assert (folder/name).is_file(),name
for doc in ('README.md','THIRD_PARTY.md','RELEASE_CHECKLIST.md'):
    (folder/doc).write_text((root/doc).read_text('utf8').replace('rc/screens/','screens/').replace(
        'rc/licenses/','licenses/').replace('rc/resolve/','resolve/'),encoding='utf8')
shutil.copyfile(root/'rc/resolve/审片技能.md',folder/'resolve/审片技能.md')
(folder/'先读我.txt').write_text('请完整解压，双击 JingJian.exe，点顶部「达芬奇 MCP」。\n先试「离线示例」。实机连接和分层操作见 README.md。\n',encoding='utf-8-sig')
files=sorted(p for p in folder.rglob('*') if p.is_file())
for file in files:
    assert file.relative_to(folder).parts[0] in {'tools','_internal','mcp','resolve','demo','licenses','screens',
        'README.md','JingJian.exe','THIRD_PARTY.md','RELEASE_CHECKLIST.md','先读我.txt'}
    assert file.suffix.lower() not in ('.env','.pem','.jjcut','.drp','.otio','.log','.pfx')
    assert file.resolve()==file.absolute()
    if file.suffix=='.lua':assert file==folder/'resolve/JingJian MCP.lua'
    if file.suffix in ('.md','.json','.txt','.lua'):
        body=file.read_bytes()
        assert not re.search(rb'sk-[a-zA-Z0-9_-]{20,}|[A-Z]:[\\/](Users|AIworkspace)[\\/]',body,re.I),file.name
dest=folder.parent/(folder.name+'.zip')
with ZipFile(dest,'x',compression=ZIP_DEFLATED,compresslevel=1) as z:
    for p in files:z.write(p,p.relative_to(folder.parent))
with ZipFile(dest) as z:assert z.testzip() is None and len(z.namelist())==len(files)
with dest.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
info=dict(name=dest.name,bytes=dest.stat().st_size,files=len(files),sha256=digest)
print(info)
(root/'docs/video-agent/v04/package.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf8',newline='\n')
