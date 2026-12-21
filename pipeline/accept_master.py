"""G1 fault injection. Mutation is limited to test copies extracted beneath master-work."""
from pathlib import Path
import shutil,tempfile,subprocess,copy
from . import master_qc as qc,master_av as av,voiceflow as wf,accept_roles as previous,roles,picture as pic
from .executor import check
WORK=qc.ROOT/'verification'

def faults(topic):
    case=roles.source(topic)
    root=qc.ROOT/topic
    original=wf.read(root/'report.json')
    check(not original['failures'] and original['zipSHA256']==case['package'],'正常包未先通过技术检查')
    check(not original['publishable'] and original['publicUse']=='blocked','rights')
    check(all(v=='pending' for v in original['human'].values()),'人工检查不得自动通过')
    samples=[]
    def reject(test,node,file,method):
        try:method()
        except (ValueError,FileNotFoundError) as e:
            samples.append(dict(test=test,file=file,node=node,status='rejected',reason=str(e).replace(str(folder),'isolated')))
        else:raise AssertionError(test+' not rejected')
    with tempfile.TemporaryDirectory(dir=WORK) as td:
        work=Path(td)
        source,folder=qc.unpack(topic,work)
        movie=folder/(topic+'.mp4')
        b=case['plan']['brief']
        rows=qc.timeline(case['plan'])
        def restore(name):
            shutil.copyfile(roles.FINAL/topic/name,folder/name)
            check(wf.digest(folder/name)==case['receipt']['files'][name],'restore')
        # One factor at a time before a combined failure pass.
        f=folder/'sfx.wav'
        f.rename(work/'held.wav')
        reject('missing-stem','mix','sfx.wav',lambda:av.pcm(f,b['duration']))
        check(qc.fingerprints(case,folder)['mismatch']==['sfx.wav'],'stem identity')
        restore(f.name)
        x=folder/'timeline.fcpxml'
        x.write_text(x.read_text('utf8').replace('./02-reveal.mp4','./lost.mp4'),'utf8')
        reject('broken-reference','handoff',x.name,lambda:qc.xml_check(folder,rows))
        restore(x.name)
        x.write_text(x.read_text('utf8').replace('lane="-3"','lane="-2"'),'utf8')
        reject('lane-duplicate','handoff',x.name,lambda:qc.xml_check(folder,rows))
        restore(x.name)
        # Leave the anchor inside, but move actual rendered glyphs beyond the right margin.
        ass=folder/'Bilingual.ass'
        ass.write_text(ass.read_text('utf8').replace(r'\pos(540,',r'\pos(900,',1),'utf8')
        times=av.srt(folder/'English.srt',case['timings'],'en')
        av.ass_structure(ass,case['timings'],times)
        reject('glyph-overflow','caption/hook',ass.name,lambda:av.masks(folder,movie,times,None))
        check('5%' in samples[-1]['reason'],'must detect pixels, not anchor')
        restore(ass.name)
        sub=folder/'Chinese.srt'
        sub.write_text(sub.read_text('utf8').replace('00:00:00,300','00:00:01,300',1),'utf8')
        reject('speech-outside-cue','caption/hook',sub.name,lambda:av.srt(sub,case['timings'],'zh'))
        restore(sub.name)
        with (folder/'01-hook.mp4').open('ab') as out:out.write(b'QA only')
        mismatch=qc.fingerprints(case,folder)['mismatch']
        check(mismatch==['01-hook.mp4'],'fingerprint')
        samples.append(dict(test='wrong-hash',node='motion/hook',file=mismatch[0],status='rejected',reason='SHA-256 mismatch'))
        restore('01-hook.mp4')
        plan=copy.deepcopy(case['plan'])
        plan['brief']['scope']='public'
        reject('public-scope','brief','plan.json',lambda:qc.rights(plan))
        plan=copy.deepcopy(case['plan'])
        plan['lock']['voice.kokoro@1']='stale'
        reject('wrong-voice-version','voice/hook','plan.json',lambda:qc.rights(plan))
        # Remux a copy with no AAC, retaining the picture.
        av.ff(work,'-i',movie,'-an','-c:v','copy',work/'picture-only.mp4')
        reject('no-aac','assembly',movie.name,lambda:av.media(work/'picture-only.mp4',b['duration'],True))
        check(qc.fingerprints(case,folder)['mismatch']==[],'single-factor isolation')
        # End-to-end check: the real audit must retain multiple independent defects.
        shutil.copyfile(work/'picture-only.mp4',movie)
        f.rename(work/'missing.wav')
        ass.write_text(ass.read_text('utf8').replace(r'\pos(540,',r'\pos(900,',1),'utf8')
        x.write_text(x.read_text('utf8').replace('./02-reveal.mp4','./lost.mp4'),'utf8')
        bad=qc.audit(case,folder)
        required={'manifest','fcpxml','streams','wav/sfx','sum','master-level','safe-area'}
        check(required<=set(bad['failures']) and bad['technical']=='fail' and not bad['publishable'],'漏检 '+str(bad['failures']))
        check(len(samples)==9,'missing mutation')
        wf.atomic(WORK/(topic+'-faults.json'),dict(topic=topic,zip=case['package'],normal=original['technical'],
            tests=samples,combined=bad['failures'],issues=[dict(x,detail=str(x['detail']).replace(str(folder),'isolated') if x['id']!='manifest'
                else x['detail']['mismatch']) for x in bad['items'] if x['id'] in bad['failures']]))
        return dict(standalone=len(samples),combined=bad['failures'])

def protected():
    before=wf.read(roles.ROOT/'verification'/'verified.json')['protected']
    check(before==previous.protected(),'原片、队列、F2 工件或默认规则漂移')
    for name in roles.PINS:check(roles.audit(roles.source(name))['passed'],'F2 原交付内容变化')
    return before
def main():
    with wf.exclusive(WORK):
        before=protected()
        results={k:faults(k) for k in roles.PINS}
        check(before==protected(),'保护项变化')
        wf.atomic(WORK/'faults.json',dict(results=results,before=before,unchanged=True,
             toolHashes={p.name:wf.digest(p) for p in (pic.FF,pic.PROBE,Path(qc.__file__),Path(av.__file__),Path(__file__))}))
        print(results)
if __name__=='__main__':main()
