"""One local creative revision. Neither edits the reviewed originals nor promotes defaults."""
import sys,json,re,subprocess,tempfile,shutil
from pathlib import Path
from . import offline_draft as d,master_av as av,voiceflow as wf,skill_gate,roles,blind_studies as bs,executor as ex,picture as pic
from .finish_internal import audio,DEST
from .offline_draft import require
ROOT=d.HERE/'viewer-work'
def collect(path):
    raw=path.read_bytes()
    doc=json.loads(raw)
    suite=skill_gate.suite()
    session,votes=skill_gate.validate(doc,suite)
    gate=skill_gate.evaluate(suite,[doc,doc])
    require(len(gate['pending'])==1 and not gate['rejected'] and not gate['verifiedSessions'] and not gate['promoted'],'评价边界异常')
    require(wf.key(doc)=='b5b0af42466d83251e269d9d6f51d4aa5cfb9df79becadd79b86638ed51e14c5','该剪辑仅用于本轮明确反馈')
    studies={x['id']:x for x in suite['pairs']}
    for v in votes:
        values=studies[v['study']]['parameters']
        v['meaning']={'tie':'无差异','baseline':values[0],'candidate':values[1]}[v['choice']]
        v['side']=doc['answers'][v['study']]['choice']
    folder=ROOT/'feedback'
    out=folder/(session+'.json')
    if out.exists():require(out.read_bytes()==raw,'同一会话出现不同导出')
    else:d.atomic(out,raw)
    d.atomic(folder/'evidence.json',d.dump(dict(rawSHA256=d.sha(raw),document=wf.key(doc),session=session,choices=votes,
        formalAssessment=gate,environment='user-reported-pass',priorExposure='unspecified',scope='direct-user-design-feedback')))
    print([(v['study'],v['meaning']) for v in votes],flush=True)
def ass(ms):
    return d.stamp(ms)[1:-1].replace(',','.')
def captions(src,dst):
    cues=wf.read(src/'timings.json')
    old=av.srt(src/'English.srt',cues,'en')
    # Use the pause within this shot. No borrowing time from the next line.
    windows=[];edge=0
    for row,c in zip(old,cues,strict=True):
        stop=c['until']//48
        a=edge+120;b=stop-160
        require(a*48<=c['start']<c['stop']<=b*48 and b-a>row['endMs']-row['startMs'],'需人工重新分句')
        windows.append((a,b));edge=stop
    for lang,file in [('en','English.srt'),('zh','Chinese.srt')]:
        blocks=[f"{i}\n{d.stamp(a)} --> {d.stamp(b)}\n{c[lang]}\n" for i,((a,b),c) in enumerate(zip(windows,cues),1)]
        (dst/file).write_text('\n'.join(blocks),'utf-8',newline='\r\n')
    lines=(src/'Bilingual.ass').read_text('utf-8-sig').splitlines()
    for i,line in enumerate(lines):
        if not line.startswith('Dialogue:'):continue
        parts=line.split(',',9)
        ix=next(j for j,r in enumerate(old) if abs(r['startMs']-av.millis(parts[1],True))<=6)
        parts[1:3]=map(ass,windows[ix])
        lines[i]=','.join(parts)
    (dst/'Bilingual.ass').write_text('\n'.join(lines)+'\n','utf8')
    rows=av.srt(dst/'English.srt',cues,'en')
    require(rows==av.srt(dst/'Chinese.srt',cues,'zh'),'双语不同步')
    av.ass_structure(dst/'Bilingual.ass',cues,rows)
    return rows,[dict(shot=r['shot'],oldMs=r['endMs']-r['startMs'],newMs=b-a) for r,(a,b) in zip(old,windows)]
def render(topic):
    folder=ROOT/topic
    folder.mkdir(exist_ok=True,parents=True)
    case=roles.source(topic)
    require(roles.audit(case)['passed'],'原包有变动')
    src=roles.FINAL/topic
    previous=wf.read(DEST/topic/'check.json')
    ref=DEST/topic/previous['video']
    require(wf.digest(ref)==previous['sha256'],'上一内审版已变化')
    seconds=case['plan']['brief']['duration']
    warm=topic=='Resilient'
    if warm:
        from .spring_scene import Spring
        scene=Spring()
        def frames():
            for n in range(30*seconds):yield scene.frame(n)
    else:
        assets=ex.preflight(case['plan'])
        def frames():
            for s in case['plan']['brief']['shots']:
                scene=bs.Variant(topic,s,assets[s['asset']],0)
                if s['id']=='reveal':scene.axis='motion'
                for n in range(scene.frames):
                    im=scene.frame(n)
                    band=im.crop((0,1184,720,1240))
                    im.paste(im.crop((0,1156,720,1184)),(0,1212))
                    im.paste(band,(0,1156))
                    yield im
    with tempfile.TemporaryDirectory(dir=folder) as td:
        tmp=Path(td)
        rows,readability=captions(src,tmp)
        name=topic+'-v2.mp4'
        out=tmp/name
        vf=('scale=1080:1920:flags=lanczos:out_color_matrix=bt709,setsar=1,format=yuv420p,ass=Bilingual.ass,'
            'setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709')
        cmd=[pic.FF,'-nostdin','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','1080x1920' if warm else '720x1280',
            '-framerate','30','-i','pipe:0','-i',ref,'-map','0:v:0','-map','1:a:0','-vf',vf,'-c:v','libx264',
            '-preset','veryfast','-threads','6','-crf','15','-pix_fmt','yuv420p','-c:a','copy','-colorspace','bt709',
            '-color_primaries','bt709','-color_trc','bt709','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
            '-movflags','+faststart',out]
        with subprocess.Popen(cmd,cwd=tmp,stdin=subprocess.PIPE) as enc:
            for n,im in enumerate(frames()):
                enc.stdin.write(im.tobytes())
                if n%180==0:print(topic,n,flush=True)
        require(enc.returncode==0 and n+1==seconds*30,'编码失败')
        meta=av.media(out,seconds,True)
        require(all(meta[k]=='bt709' for k in ('matrix','primaries','transfer')),'色彩信息有误')
        require(previous['aacHash']==audio(out)==audio(ref),'配音或配乐变化')
        scan=av.scan(out,seconds,tmp)
        checks=av.masks(tmp,out,rows,tmp)
        raw=av.ff(tmp,'-i',out,'-vf','crop=1080:96:0:1824,format=gray','-f','rawvideo','pipe:1').stdout
        peak=int((av.np.frombuffer(raw,'uint8').reshape(seconds*30,-1)>100).sum(1).max())
        require(peak<60,'页脚遮挡')
        av.ff(tmp,'-i',out,'-vf',av.select([62,209,393,586])+',scale=324:576,tile=4x1','-frames:v','1','-q:v','2',tmp/'sheet.jpg')
        receipt=dict(sha256=wf.digest(out),video=name,previous=previous['sha256'],feedback=wf.read(ROOT/'feedback/evidence.json')['document'],
            meta=meta,scan=scan,captions=checks,durations=readability,peakBottom=peak,aac=audio(out),
            human='pending',rights='internal-preview',publishable=False,defaultChanged=False,
            files={f.name:wf.digest(f) for f in tmp.iterdir()})
        for f in tmp.iterdir():f.replace(folder/f.name)
        d.atomic(folder/'check.json',d.dump(receipt))
        print(topic,readability,flush=True)
if __name__=='__main__':
    if sys.argv[1]=='collect':collect(Path(sys.argv[2]))
    else:render(sys.argv[1])
