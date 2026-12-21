"""Count handwritten nonblank physical lines from Git, not generated work directories."""
import json, subprocess, statistics as stats
from pathlib import Path

home = Path(__file__).resolve().parent
out = home/'docs/video-agent/optimization'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=home)
def measure(ref):
    files={}
    for name in git('ls-tree','-rz','--name-only',ref).decode().split('\0'):
        path=Path(name)
        if path.suffix not in {'.py','.cmd','.js','.html','.css','.ps1'} or name.startswith('docs/'):
            continue
        group='production'
        if path.name.startswith('test_'):
            group='unit'
        elif path.name.startswith(('accept_', 'verify_', 'measure_', 'check_', 'run_regression')):
            group='audit'
        files[name]={'group':group}
    raw=git('archive','--format=tar',ref)
    import tarfile,io
    with tarfile.open(fileobj=io.BytesIO(raw)) as tree:
        for name,v in files.items():
            data=tree.extractfile(name).read().decode('utf-8-sig')
            v['lines']=sum(1 for x in data.splitlines() if x.strip())
    return dict(ref=git('rev-parse',ref).decode().strip(),files=files,
                totals={k:sum(v['lines'] for v in files.values() if v['group']==k)
                        for k in ['production','unit','audit']})
if __name__=='__main__':
    import sys
    if len(sys.argv)==3:
        data = [measure(ref) for ref in sys.argv[1:]]
        (out.parent/'r43/lines.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
        print([r['totals'] for r in data])
    else:
        data=[measure(s) for s in ['accepted','9623f98']]
        (out/'lines.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
        print([r['totals'] for r in data])
        rows=json.loads((out/'results.json').read_text('utf8'))
        for key in ('coldPlusImport','reopenWall'):
            print(key,[stats.median(r[key][j] for r in rows) for j in (0,1)])
        for key in ('cold','edit'):
            print(key, {k:[round(stats.median(r[key]['stages'][j][k] for r in rows),3) for j in (0,1)] for k in rows[0][key]['stages'][0]})
        for phase in ['cold','edit','return']:
            print(phase,rows[0][phase]['runs'])
        print('aggregate with import', [stats.median(r['coldPlusImport'][i]+r['edit']['seconds'][i]+r['return']['seconds'][i] for r in rows) for i in range(2)])
