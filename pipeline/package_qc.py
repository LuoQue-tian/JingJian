from pathlib import Path
import json,hashlib,zipfile,shutil,wave
p=Path(__file__).resolve().parents[1]
fine=p/'production/fine'
out=fine/'resolve'
base=fine/'runs/1a03f18201b1'
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
media=[base/k for k in ['clean.mp4','Spect-Fine.mp4','voice.wav','music.wav','sfx.wav','Chinese.srt','English.srt','Bilingual.ass']]
media+=[out/n for n in ['Ribbon26.mp4','sfx-recut.wav']]
files={('Media/'+f.name):f for f in media}
files.update({n:out/n for n in ['P2_Spect_75.drp','resolve-qc.json','README.md']})
checks={k:sha(v) for k,v in files.items()}
with zipfile.ZipFile(out/'P2_Spect_75.zip','w',zipfile.ZIP_STORED,allowZip64=True) as z:
    for k,f in files.items():z.write(f,k)
    z.writestr('sha256.json',json.dumps(checks,indent=2))
with zipfile.ZipFile(out/'P2_Spect_75.zip') as z:
    assert z.testzip() is None
    for k,h in checks.items():
        with z.open(k) as f: assert hashlib.file_digest(f,'sha256').hexdigest()==h
print('Archive verified',len(files), (out/'P2_Spect_75.zip').stat().st_size)
for name,job in [('Zira','1ec4bd55a63a9d85cc4411c2f7ceb636b16af04bf399461c4ff52327387e9c3d'),('Kokoro','c76bee0054232f03f6bd315d6ef2fb5b8e472d83c2f1da4a9ff9bdee9046ba7c')]:
    folder=p/'pipeline/work/jobs'/job
    voice=folder/'voice.wav'
    with wave.open(str(voice)) as w:assert w.getnframes()==3600000 and w.getsampwidth()==2 and w.getnchannels()==1 and w.getframerate()==48000
    assert sha(voice)==json.loads((folder/'receipt.json').read_text())['sha256']
    shutil.copyfile(voice,p/'pipeline'/(name+'.wav'))
    print(name,sha(voice))
