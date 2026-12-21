"""Local edit operations shared by Tk and a UTF-8 JSON Lines client."""
import argparse
import contextlib
import json
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory

from .desk_core import authorize
from .quick_edit import Conflict, Draft, ag, wf

# A host binds one run and grants capabilities. Requests cannot change either.
OPS = {
    # permission, ordered client fields, handler, requires revision argument
    'timeline': ('view', (), Draft.timeline, False),
    'shot': ('view', ('shot',), Draft.shot, False),
    'frame': ('view', ('shot',), Draft.preview, False),
    'compare': ('view', ('shot',), Draft.compare, False),
    'preview': ('view', ('start', 'end'), Draft.interval, True),
    'edit': ('edit', ('shot', 'text'), Draft.edit, True),
    'rollback': ('edit', (), Draft.rollback, True),
    'export': ('export', (), Draft.export, True),
}


class Session:
    def __init__(self, root, run, *, edit=False, export=False):
        self.draft = Draft(root, run)
        self.grants = {'view': True, 'edit': edit is True, 'export': export is True}

    @property
    def version(self):
        return f"{self.draft.run}:{self.draft.version['revision']}"

    def call(self, op, *, version=None, **args):
        fields, handler, revision_arg = authorize(OPS,self.grants,op,args)
        if 'shot' in args and type(args['shot']) is not str:
            raise ValueError('镜头编号必须是字符串')
        d = self.draft
        rev = d.version['revision']
        refresh = op == 'timeline' and version is None
        if not refresh and version != self.version:
            raise Conflict('版本不匹配，请重新读取时间线')
        try:
            d._active(rev)
        except Conflict:
            if not refresh:
                raise
            self.draft = d = Draft(d.root, d.run)
        values = [args[k] for k in fields]
        if revision_arg:
            values.append(rev)
        return handler(d, *values)


def response(session, line, folder):
    """Return small JSON values. Media is valid until the next request or EOF."""
    try:
        request = json.loads(line)
        if not isinstance(request, dict) or 'op' not in request:
            raise ValueError('需要带 op 的请求对象')
        op = request['op']
        with contextlib.redirect_stdout(sys.stderr):
            result = session.call(**request)
        if op in ('preview', 'compare', 'frame'):
            paths = []
            if op == 'preview':
                paths.append(folder/'clip.mov')
                paths[0].write_bytes(result.movie)
            else:
                frames = ('before','after') if op=='compare' else ('current',)
                images = result if op=='compare' else (result,)
                for name, image in zip(frames, images, strict=True):
                    paths.append(folder/(name+'.png'))
                    image.save(paths[-1])
            result = [dict(path=str(p), sha256=wf.digest(p)) for p in paths]
            session.draft._active(session.draft.version['revision'])
        elif op == 'export':
            result = {k:result[k] for k in ('run','package','nodes','publishable')}
        return dict(ok=True, version=session.version, result=result)
    except Conflict as exc:
        return dict(ok=False, error='conflict', message=str(exc))
    except PermissionError as exc:
        return dict(ok=False, error='denied', message=str(exc))
    except (TypeError, ValueError, RecursionError) as exc:
        return dict(ok=False, error='invalid', message=str(exc))
    except (KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        return dict(ok=False, error='unavailable', message=str(exc)[:200])


def serve(session, source, output):
    line = source.readline()
    while line:
        with TemporaryDirectory(dir=session.draft.root) as td:
            reply = response(session, line, Path(td))
            print(json.dumps(reply, ensure_ascii=True), file=output, flush=True)
            line = source.readline()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', help='已验收版本，默认使用本地示例')
    parser.add_argument('--edit', action='store_true', help='允许修改和还原草稿')
    parser.add_argument('--export', action='store_true', help='允许本机完整导出')
    opts = parser.parse_args()
    run = opts.run or wf.read(ag.ROOT/'demo.json')['run']
    serve(Session(ag.ROOT, run, edit=opts.edit, export=opts.export), sys.stdin.buffer, sys.stdout)


if __name__ == '__main__':
    main()
