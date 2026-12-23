"""Reject accidental local data and large binaries before committing."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = re.compile(rb'sk-[a-zA-Z0-9_-]{12,}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----|https://[\w.-]+\.feishu\.cn/|[A-Z]:[\\/]Users[\\/]([^\\/]+)[\\/]', re.I)
ALLOWED = {'.py','.cmd','.ps1','.md','.json','.html','.frag','.ts','.lua','.txt','.in','.yml'}


def audit():
    bad = []
    files = subprocess.check_output(['git','ls-files','--stage','-z'],cwd=ROOT).split(b'\x00')
    size = 0
    with subprocess.Popen(['git','cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=ROOT) as proc:
        for item in filter(None, files):
            meta, raw = item.split(b'\t',1)
            name = raw.decode('utf8')
            file = Path(name)
            mode,sha,stage = meta.split()
            if (mode not in (b'100644', b'100755') or stage!=b'0'
                or file.suffix not in ALLOWED and name not in ('.gitignore','.gitattributes','LICENSE','vendor/resolve_mcp/LICENSE','docs/video-agent/target.svg')
                or name.endswith('.local.json') or file.parts[0] in ('bench','production','release','.archify')):
                bad.append(name)
                continue
            proc.stdin.write(sha+b'\n')
            proc.stdin.flush()
            header=proc.stdout.readline()
            n=int(header.split()[-1])
            body=proc.stdout.read(n)
            proc.stdout.read(1)
            size+=n
            if n>2_000_000 or b'\x00' in body or PRIVATE.search(body):
                bad.append(name)
        proc.stdin.close()
    if proc.returncode:
        raise RuntimeError('git cat-file failed')
    print(f'{len(files)-1} files / {size} bytes / {len(bad)} flagged')
    for path in bad:
        print(path)
    return bool(bad)


if __name__=='__main__':
    sys.exit(audit())
