"""Make independent Resolve staging and relink directories from audited local handoffs."""
import csv,hashlib,json,re,shutil,sys,xml.etree.ElementTree as ET
from pathlib import Path
from . import roles,voiceflow as wf
from .executor import check
ROOT=wf.HOME/'resolve-work'
AUDIO=['voice.wav','music.wav','sfx.wav']
def stage(topic,src,root):
    check(re.fullmatch('[A-Za-z0-9_-]+',topic),'无效主题')
    rows=list(csv.DictReader((src/'timeline.csv').read_text('utf-8-sig').splitlines()))
    files=[row['source'] for row in rows]+AUDIO
    check(rows and len(set(files))==len(files) and all(re.fullmatch('[A-Za-z0-9_-]+[.](mp4|wav)',f) for f in files),'素材路径或重名冲突')
    xml=ET.parse(src/'timeline.fcpxml')
    refs=[e.attrib['src'] for e in xml.findall('.//media-rep')]
    check(sorted(refs)==sorted('./'+n for n in files),'时间线引用与清单不同')
    cuts=[];n=0
    for row in rows:
        a,b=int(row['startFrame']),int(row['endExclusive'])
        check(a==n and b>a and int(row['fps'])==30,'切点不连续')
        cuts.append([a,b]);n=b
    folder=root/topic
    meta=dict(topic=topic,frames=n,cuts=cuts,fps=30,media=files,xml=wf.digest(src/'timeline.fcpxml'),
              hashes={f:wf.digest(src/f) for f in files})
    for group in ['import','linked','evidence']:
        dst=folder/group;dst.mkdir(parents=True,exist_ok=True)
        if group=='evidence':continue
        for f,h in {**meta['hashes'],**({'timeline.fcpxml':meta['xml']} if group=='import' else {})}.items():
            dest=dst/f
            if not dest.exists():shutil.copyfile(src/f,dest)
            check(wf.digest(dest)==h,'副本已变化 '+f)
    plan=folder/'expected.json'
    if plan.exists():check(wf.read(plan)==meta,'已绑定的工程输入发生改变')
    else:wf.atomic(plan,meta)
    return meta
def prepare():
    for topic in roles.PINS:
        check(roles.audit(roles.source(topic))['passed'],'原交接包异常')
        meta=stage(topic,roles.FINAL/topic,ROOT)
        print(topic,meta['frames'],meta['cuts'],len(meta['hashes']))
if __name__=='__main__':prepare()
