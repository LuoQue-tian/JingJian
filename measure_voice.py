"""Instrument actual local session creation and inference. No playback."""
from pathlib import Path
import tempfile, time, json
from pipeline import agent_production as ag, voiceflow as wf

clock = time.perf_counter
speech = wf.speech
assert speech._kokoro_state is None
load = speech._load_kokoro
records = []
class MeasuredSession:
    def __init__(self, session):
        self.session = session
    def run(self, *args):
        start = clock()
        out = self.session.run(*args)
        records[-1]['inference'] = clock() - start
        return out

def measured():
    row = records[-1]
    row['cached'] = speech._kokoro_state is not None
    start = clock()
    state = load()
    row['load'] = clock() - start
    if not row['cached']:
        state['session'] = MeasuredSession(state['session'])
    return state

if __name__ == '__main__':
    example = wf.read(wf.HOME/'agent-examples.json')[0]
    with tempfile.TemporaryDirectory() as td:
        speech._load_kokoro = measured
        try:
            for repeat in range(2):
                for n, (text, _, _) in enumerate(example['lines']):
                    ipa = ag.speech.phonemes(text)
                    row = dict(repeat=repeat, shot=n+1)
                    records.append(row)
                    start = clock()
                    res = speech.synthesize(dict(provider='kokoro',ipa=ipa,text=text,speed=.97), Path(td)/'voice.wav')
                    row.update(total=clock()-start,sha256=res['sha256'])
                    print(row, flush=True)
        finally:
            speech._load_kokoro = load
    assert [x['cached'] for x in records] == [False]+[True]*5
    assert all(a['sha256']==b['sha256'] for a,b in zip(records[:3],records[3:]))
    Path('docs/video-agent/r2/voice.json').write_text(json.dumps(records,indent=2),'utf8')
