"""Decode the Windows acceptance exports. Field's burned-in minute digit audits every output frame."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from pipeline import cut_media as media, studio_session as studio, voiceflow as wf


def frames(path,filters):
    return media.run('ffmpeg','-v','error','-nostdin','-xerror','-i',path,
                     '-an','-vf',filters+',format=gray','-f','rawvideo','pipe:1').stdout


def minute_test(path):
    # The source clock has constant-width digits. Compare shifted/scaled templates
    # for 01, 05 and 09 minutes. A 10% camera move shifts this digit ~12 pixels.
    def binary(data):
        return (np.frombuffer(data,np.uint8).reshape(-1,66,56)>155)
    filters = 'crop=56:66:170:130'
    candidates = []
    for pos in [70,310,550]:
        raw = media.run('ffmpeg','-v','error','-ss',str(pos),'-i',studio.DEMO,'-frames:v','1',
                        '-vf',filters+',format=gray','-f','rawvideo','pipe:1').stdout
        candidates.append(binary(raw)[0])
    actual = binary(frames(path,filters))
    measures = []
    for candidate in candidates:
        measures.append(np.min([np.count_nonzero(actual[:,4:58,6:42]!=np.roll(candidate,(-dy,-dx),(0,1))[4:58,6:42],
                           axis=(1,2)) for dx in range(15) for dy in range(4)],axis=0))
    order = np.argmin(measures,axis=0)
    assert list(order)==[0]*540+[2]*510, np.unique(order,return_counts=True)
    return dict(zip(['minute01','excluded05','minute09'],map(int,np.bincount(order,minlength=3))))


def measure(folder):
    session = studio.Session.open(folder)
    d = session.data
    kind = 'Greet' if 'run' in d['origin'] else 'Field'
    paths = [folder/(kind+'-'+side+'.mp4') for side in 'AB']
    audio = []
    for path,side in zip(paths,'AB'):
        assert studio.review_render.verify(path,d['frames'])==d[side]['sha']
        pcm = media.run('ffmpeg','-v','error','-i',path,'-vn','-f','s16le','pipe:1').stdout
        assert np.frombuffer(pcm,'<i2').std()>50
        audio.append(hashlib.sha256(pcm).hexdigest())
    assert audio[0]==audio[1]
    b = studio.Project.open(session.path('B','.jjcut'))
    rows = b.rows
    b.call('rollback',version=b.version)
    assert b.rows==session.project.rows
    report = dict(folder=folder.name,frames=d['frames'],pcm=audio[0],origin=d['origin'],
                  notes=d['B']['notes'],decisions=d['B']['details'],rows=rows,
                  copied=[r.get('copied',False) for r in d['B']['chunks']],cached=[r['hit'] for r in d['B']['chunks']],sha={s:d[s]['sha'] for s in 'AB'})
    if kind=='Field':
        assert all(r['b']<=9120 or r['a']>=9660 for r in rows+session.project.rows)
        report['decodedMinutes'] = [minute_test(p) for p in paths]
        filt,w,h = 'scale=320:180',320,180
    else:
        assert report['cached']==[False,False,True]
        job, = folder.glob('JJ_*/review.json')
        info = wf.read(job)
        assert info['rows']==rows and info['layers']==b.sources[0]['layers']
        report['resolveStaged'] = info['project']
        filt,w,h = 'scale=270:480',270,480
    a,b = [np.frombuffer(frames(p,filt),np.uint8).reshape(-1,h,w) for p in paths]
    delta = np.abs(a.astype(np.int16)-b)
    report['meanDelta'] = [round(float(x.mean()),4) for x in
                           (delta[60],delta[180],delta[300]) if len(x)]
    if kind=='Greet':
        assert not delta[240:].any()
        report['face'] = [round(float(delta[i,:225].mean()),4) for i in (60,120,180,239)]
        report['caption'] = [round(float(delta[i,370:450].mean()),4) for i in (60,180,220)]
        assert report['face'][0]>2 and report['face'][3]>report['face'][2]>report['face'][1]
        assert max(report['caption'])<2
    else:
        report['meanDelta'] = [round(float(delta[i].mean()),4) for i in (60,570,720,839,870)]
        assert report['meanDelta'][0]>2 and report['meanDelta'][2]>2
        if any(r.get('review',{}).get('motion')=='pull' for r in rows):
            assert report['meanDelta'][3]<1, '未在选区末帧回到原景'
        else:
            assert report['meanDelta'][3]>2  # 0.5 baseline
        assert not delta[540:600].any() and not delta[840:].any()
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    measure(Path(sys.argv[1]).resolve())
