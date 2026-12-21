"""Replay native timeline evidence without starting Resolve or touching its library."""
import json,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from . import resolve_bridge as bridge,voiceflow as wf,master_av as av
from .executor import check
ROOT=bridge.ROOT
PHASES={'before':'import','offline':None,'after':'linked','reopened':'linked'}
def inspect(data,expected,folder,phase):
    group=PHASES[phase]
    tracks=data['tracks']['children']
    rate=expected['fps']
    def clock(c,v):return c['rate']==rate and c['value']==v
    check(clock(data['global_start_time'],0),'时间线起点错误')
    check([a['kind'] for a in tracks]==['Video','Audio','Audio','Audio'],'轨道布局错误')
    found=[]
    for i,tr in enumerate(tracks):
        spans=expected['cuts'] if i==0 else [[0,expected['frames']]]
        check(len(tr['children'])==len(spans) and tr.get('enabled',True),'轨道缺片或禁用')
        for c,(start,stop) in zip(tr['children'],spans,strict=True):
            name=expected['media'][len(found)]
            check(c['name']==name and c['enabled'] and c['OTIO_SCHEMA'].startswith('Clip.'),'片段名称或状态错误')
            sr=c['source_range']
            check(clock(sr['start_time'],0) and clock(sr['duration'],stop-start),'片段时长或源入点错误')
            ref=c['media_references'][c['active_media_reference_key']]
            if group:
                check(ref['OTIO_SCHEMA']=='ExternalReference.1','媒体缺失')
                path=folder/group/name
                check(Path(ref['target_url'])==path and wf.digest(path)==expected['hashes'][name],'同名错链或文件变化')
            else:check(ref['OTIO_SCHEMA']=='MissingReference.1' and not ref.get('target_url'),'未真实断开媒体')
            found.append(dict(track='A'+str(i) if i else 'V1',file=name,start=start,end=stop,location=group))
    return found
def picture(folder,name,index,at):
    still=folder/'evidence'/f'shot{index}.png'
    with Image.open(still) as image:
        check(image.size==(1080,1920),'达芬奇静帧画幅错误')
        thumb=image.convert('RGB').resize((216,384),Image.Resampling.LANCZOS)
    raw=av.ff(folder,'-i',folder/'linked'/name,'-vf',f'select=eq(n\\,{at}),scale=216:384:flags=lanczos,format=rgb24',
        '-frames:v','1','-f','rawvideo','pipe:1').stdout
    a=np.asarray(thumb,dtype=float);b=np.frombuffer(raw,'uint8').reshape(a.shape).astype(float)
    delta=float(abs(a-b).mean());corr=float(np.corrcoef(a.ravel(),b.ravel())[0,1])
    print(folder.name,index,round(delta,3),round(corr,4),flush=True)
    check(delta<9 and corr>.96,'达芬奇静帧与源画面偏差过大')
    return thumb,dict(source=name,localFrame=at,mae=delta,correlation=corr,sha256=wf.digest(still))
def verify():
    backup=ROOT/'P2_Agent_Relink_1215.drp'
    with zipfile.ZipFile(backup) as z:
        check(z.testzip() is None and 'project.xml' in z.namelist() and
            len([k for k in z.namelist() if k.startswith('SeqContainer/') and k.endswith('.xml')])>=2,'备份异常')
    report=dict(project=backup.stem,backup=wf.digest(backup),resolve='21.2.1.7',topics={},scope='F2-clean-with-three-stems',
        approval='technical-only',subtitlesImported=False,rendered=False,restoreTested=False,publishable=False)
    sheet=Image.new('RGB',(864,768))
    for y,topic in enumerate(('Resilient','Intermittent')):
        folder=ROOT/topic
        expected=wf.read(folder/'expected.json')
        check(expected['topic']==topic,'主题变更')
        check(bridge.roles.audit(bridge.roles.source(topic))['passed'],'F2 来源变化')
        source=bridge.roles.FINAL/topic
        check(expected['xml']==wf.digest(source/'timeline.fcpxml')==wf.digest(folder/'import/timeline.fcpxml'),'时间线版本变化')
        check(all(wf.digest(source/name)==h for name,h in expected['hashes'].items()),'来源不符')
        result=dict(frames=expected['frames'],fps=expected['fps'],phases={},stills=[])
        for phase in PHASES:
            f=folder/'evidence'/(phase+'.otio')
            result['phases'][phase]=dict(otio=wf.digest(f),clips=inspect(wf.read(f),expected,folder,phase))
        for i,(a,b) in enumerate(expected['cuts']):
            im,proof=picture(folder,expected['media'][i],i+1,(b-a)//2)
            sheet.paste(im,(i*216,y*384));result['stills'].append(dict(proof,frame=(a+b)//2))
        report['topics'][topic]=result
    sheet.save(ROOT/'contact.jpg',quality=94)
    report['sheet']=wf.digest(ROOT/'contact.jpg')
    wf.atomic(ROOT/'verification.json',report)
    print('PASS: 2 timelines, 14 offline and relinked media, 8 frame matches')
if __name__=='__main__':verify()
