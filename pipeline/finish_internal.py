"""Independent internal review copies. Leave all sealed F2, G1 and G2 inputs intact."""
from pathlib import Path
import shutil,tempfile,json
from . import offline_draft as d,master_av as av,voiceflow as wf
from .offline_draft import require
DEST=d.HERE/'finishing-work'
BASE=d.HERE/'run-work/verification/release/final'
SHOTS=['01-hook.mp4','02-reveal.mp4','03-roots.mp4','04-recall.mp4']
def audio(path):
    return av.ff(path.parent,'-i',path,'-map','0:a:0','-c:a','copy','-f','hash','-hash','sha256','pipe:1').stdout.decode().strip()
def finish(topic):
    report,origin=d.evidence(topic)
    items={a['id']:a['detail'] for a in report['items']}
    src=BASE/topic
    hashes={f:items['manifest']['files'][f]['observed'] for f in [*SHOTS,'Bilingual.ass',topic+'.mp4']}
    def pin():
        require(all(wf.digest(src/f)==h for f,h in hashes.items()),'输入版本变化')
    pin()
    root=DEST/topic
    root.mkdir(parents=True,exist_ok=True)
    movie=root/(topic+'-internal.mp4')
    seconds=report['duration']
    with tempfile.TemporaryDirectory(dir=root) as td:
        work=Path(td)
        for f in SHOTS+['Bilingual.ass']:shutil.copyfile(src/f,work/f)
        (work/'order.txt').write_text(''.join('file '+x+'\n' for x in SHOTS),'ascii')
        # On these two fixed layouts the two adjacent 28px bands hold the divider and running foot.
        vf=('swaprect=w=720:h=28:x1=0:y1=1184:x2=0:y2=1156,swaprect=w=720:h=28:x1=0:y1=1212:x2=0:y2=1184,'
            'scale=1080:1920:flags=lanczos:in_color_matrix=bt601:out_color_matrix=bt709,setsar=1,'
            'ass=Bilingual.ass,format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709')
        srcvideo=src/(topic+'.mp4')
        output=work/movie.name
        av.ff(work,'-f','concat','-safe','1','-i','order.txt','-i',srcvideo,
            '-map','0:v:0','-map','1:a:0','-vf',vf,'-c:v','libx264','-preset','veryfast','-crf','15',
            '-threads','6','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
            '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-c:a','copy','-movflags','+faststart',output)
        meta=av.media(output,seconds,True)
        require(all(meta[k]=='bt709' for k in ['primaries','matrix','transfer']),str(meta))
        snd=audio(srcvideo)
        require(snd==audio(output),'AAC changed')
        scan=av.scan(output,seconds,work)
        rows=av.masks(work,output,items['srt/en'],work)
        require(all(max(r['bottomMarginBrightPixels'],r['topMarginBrightPixels'])<60 for r in rows),'边缘风险')
        # Every decoded frame, only the bottom 5% band, same brightness threshold as G1.
        raw=av.ff(work,'-i',output,'-vf','crop=1080:96:0:1824,format=gray','-f','rawvideo','pipe:1').stdout
        peak=int((av.np.frombuffer(raw,'uint8').reshape(seconds*30,-1)>100).sum(1).max())
        require(peak<60,'页脚越界')
        pin()
        out=dict(topic=topic,inputs=hashes,originalG1=origin,video=movie.name,sha256=wf.digest(output),media=meta,
            scan=scan,aacHash=snd,originalAudioMatched=True,before=items['safe-area'],after=rows,
            maxBrightPixelsBottom5Percent=peak,footerShiftPixels=-42,filter=vf,
            human=report['human'],externalUse='blocked',approved=False,scope='internal-preview',replacesOriginal=False)
        for name in ('edges.jpg','captions.jpg',movie.name):(work/name).replace(root/name)
        d.atomic(root/'check.json',d.dump(out))
        print(topic,meta['frames'],meta['primaries'],meta['transfer'],peak,snd,flush=True)
if __name__=='__main__':
    for topic in d.TOPICS:finish(topic)
