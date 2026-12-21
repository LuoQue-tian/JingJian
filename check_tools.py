"""Compare Tk edits with a real JSONL subprocess. Each uses a private R2 snapshot."""
import hashlib, json, shutil, subprocess, sys, time, wave
from pathlib import Path
from PIL import Image
from measure_range import hashes, ff, receipt, ag, wf, R1

OUT = Path('docs/video-agent/r43')
RUN = wf.read(ag.ROOT/'demo.json')['run']
TEXT = R1['zh']


def prepare(root):
    for part in ('runs', 'deliveries'):
        shutil.copytree(ag.ROOT/part/RUN, root/part/RUN)
    for n in wf.read(root/'runs'/RUN/'state.json')['nodes']:
        shutil.copytree(ag.ROOT/'cache'/n['key'],root/'cache'/n['key'])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def image_hash(path):
    with Image.open(path) as im:
        return digest(im.convert('RGB').tobytes())


def movie_proof(root, movie):
    frames = hashes(root,'-i',movie)
    audio = ff(root,'-i',movie,'-map','0:a','-f','s16le','-')
    with wave.open(str(root/'deliveries'/RUN/'mix.wav')) as source:
        source.setpos(91*1600)
        assert audio==source.readframes(60*1600)
    assert len(frames)==60 and len(audio)==96000*4
    return dict(frames=wf.key(frames), pcm=digest(audio), movie=wf.digest(movie))


def delivery(root, state, phase):
    result = receipt(root, state, phase)
    result['tasks'] = state['nodes']
    return result


def cli(root):
    prepare(root)
    # Bind the host to a disposable root, never let JSON supply a path.
    host = ("import sys;from pathlib import Path;from pipeline import edit_tools as t;"
            "t.ag.ROOT=Path(sys.argv.pop(1));t.main()")
    cmd = [sys.executable,'-B','-X','utf8','-c',host,str(root),'--run',RUN,'--edit','--export']
    times = {}
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
        version = None
        def request(op, **kwargs):
            nonlocal version
            t = time.perf_counter()
            child.stdin.write((json.dumps(dict(op=op,version=version,**kwargs))+'\n').encode())
            child.stdin.flush()
            reply = json.loads(child.stdout.readline())
            times.setdefault(op,[]).append(time.perf_counter()-t)
            assert reply['ok'],reply
            version = reply['version']
            return reply['result']
        try:
            record = dict(before=request('timeline'))
            assert request('shot',shot='s02')==record['before'][1]
            assert request('edit',shot='s02',text=TEXT)==1
            record['changed']=request('timeline')
            pair = request('compare',shot='s02')
            record['images']=[image_hash(i['path']) for i in pair]
            assert record['images'][0]!=record['images'][1]
            movie, = request('preview',start=91,end=151)
            assert not Path(pair[0]['path']).exists()
            record['clip']=movie_proof(root, Path(movie['path']))
            assert record['clip']['movie']==movie['sha256']
            assert not any(p.name!=RUN for p in (root/'deliveries').iterdir())
            record['export']=delivery(root,request('export'),'edit')
            assert not Path(movie['path']).exists()
            assert request('rollback')==2
            record['restored']=request('timeline')
            record['return']=delivery(root,request('export'),'return')
        finally:
            child.stdin.close()
    assert child.returncode==0
    return record,times
