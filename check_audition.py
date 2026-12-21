"""Audition both scores via real FFplay at application volume zero."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import subprocess
import time
import tkinter as tk
from pipeline.director_desk import Director, sb


if __name__=='__main__':
    hashes = []
    player = subprocess.run
    def muted(args, **kwargs):
        assert '-nodisp' in args
        hashes.append(sb.wf.digest(args[-1]))
        args[args.index('-volume')+1] = '0'
        return player(args,**kwargs)

    with TemporaryDirectory() as tmp:
        top = tk.Tk()
        top.withdraw()
        d = Director(top,Path(tmp))
        d.load(sb.propose('Orbit',sb.AUDIENCES[1]))
        for i in (0,1):
            d.music.current(i)
            d.changed()
            d.save.invoke()
            with patch.object(subprocess,'run',side_effect=muted):
                d.listen.invoke()
                deadline = time.monotonic()+20
                while d.busy:
                    top.update()
                    assert time.monotonic()<deadline
                    time.sleep(.05)
            assert '试听结束' in d.status.cget('text'), d.status.cget('text')
        assert len(set(hashes)) == 2
        print('PASS',top.winfo_reqwidth(),top.winfo_reqheight())
        d.close()
        sb.wf.atomic(Path('docs/video-agent/r42/audition.json'),dict(volume=0,duration=5,hashes=hashes))
