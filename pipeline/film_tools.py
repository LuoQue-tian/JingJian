"""F2 node bindings. Asset sources are resolved by the D5 lock only."""
import csv,shutil,subprocess,xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image
from . import voiceflow as wf,picture as pic,episode,film_audio as audio,film_art as art

def build(tmp,n,plan,deps,assets):
    b=plan['brief'];topic=b['topic']
    kind,_,k=n['id'].partition('/')
    s=next((s for s in b['shots'] if s['id']==k),None)
    if kind=='brief':wf.atomic(tmp/'spec.json',n['input'])
    elif kind=='script':wf.atomic(tmp/'script.json',dict(n['input'],ipa=audio.IPA[topic][k]))
    elif kind=='score':audio.score(tmp,topic,b['duration'])
    elif kind=='voice':audio.voice(tmp,topic,k,s)
    elif kind=='caption':
        cue=wf.read(deps['voice/'+k]/'cue.json')
        wf.atomic(tmp/'caption.json',dict(cue,zh=s['zh']))
    elif kind=='board':
        wf.atomic(tmp/'layout.json',dict(n['input'],shift=-50 if s['direction'].endswith('小幅上移') else 0))
        art.Scene(topic,s,assets[s['asset']],wf.read(tmp/'layout.json')['shift']).frame(64).save(tmp/'board.jpg',quality=95)
    elif kind=='motion':
        layout=wf.read(deps['board/'+k]/'layout.json')
        art.render(tmp,topic,s,assets[layout['asset']],layout['shift'])
    elif kind=='fx':
        src=assets[s['fx']]
        if not len(audio.read(src)):raise ValueError('empty sfx')
        shutil.copyfile(src,tmp/'hit.wav')
    elif kind=='mix':audio.mix(tmp,b,deps)
    elif kind=='subtitles':
        lines=[];vo=[];offset=0
        for shot in b['shots']:
            name=shot['id']
            c=wf.read(deps['caption/'+name]/'caption.json')
            end=offset+shot['seconds']*48000
            lines.append(dict(id=name,en=c['en'],zh=c['zh'],until=end))
            vo.append(dict(start=offset+c['start'],stop=offset+c['stop']))
            offset=end
        episode.subtitles(tmp,dict(cues=lines),vo)
        wf.atomic(tmp/'timings.json',[dict(x,**v) for x,v in zip(lines,vo)])
    elif kind=='assembly':
        entries=[]
        for i,shot in enumerate(b['shots']):
            name=f'clip{i}.mp4'
            shutil.copyfile(deps['motion/'+shot['id']]/'clip.mp4',tmp/name)
            entries.append('file '+name)
        (tmp/'list.txt').write_text('\n'.join(entries)+'\n','ascii')
        shutil.copyfile(deps['subtitles']/'Bilingual.ass',tmp/'Bilingual.ass')
        pic.command(tmp,'-f','concat','-safe','1','-i','list.txt','-i',deps['mix']/'mix.wav',
            '-map','0:v','-map','1:a','-vf','scale=1080:1920:flags=lanczos:in_color_matrix=bt601:out_color_matrix=bt709,setsar=1,ass=Bilingual.ass,format=yuv420p',
            '-c:v','libx264','-preset','veryfast','-crf','15','-threads','6','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
            '-c:a','aac','-b:a','256k','-movflags','+faststart','preview.mp4')
    elif kind=='review':
        src=deps['assembly']/'preview.mp4'
        frames=30*b['duration']
        pic.verify(src,dict(fps=[30,1],samples=frames*1600),frames,(1080,1920),True)
        pic.command(tmp,'-xerror','-i',src,'-f','null','-')
        pic.command(tmp,'-i',src,'-vf','fps=1/2,scale=216:384,tile=6x2','-frames:v','1','-q:v','2','sheet.jpg')
        shutil.copyfile(src,tmp/'preview.mp4')
        wf.atomic(tmp/'review.json',dict(frames=frames,samples=frames*1600,sha256=wf.digest(src),
            decode=True,technical='pass',human='pending',checks=['口播发音与重音','运动衔接','字幕可读性','配乐避让']))
    elif kind=='handoff':
        handoff(tmp,b,deps)
    else:raise ValueError('No adapter')

def handoff(tmp,b,deps):
    for node,names in [('review',['sheet.jpg','review.json']),('mix',['voice.wav','music.wav','sfx.wav','mix.wav']),
                        ('subtitles',['English.srt','Chinese.srt','Bilingual.ass','timings.json'])]:
        for f in names:shutil.copyfile(deps[node]/f,tmp/f)
    # Reference copy bundled through the verified review node.
    shutil.copyfile(deps['review']/'preview.mp4',tmp/(b['topic']+'.mp4'))
    rows=[]
    for i,s in enumerate(b['shots']):
        name=f"{i+1:02d}-{s['id']}.mp4"
        shutil.copyfile(deps['motion/'+s['id']]/'clip.mp4',tmp/name)
        rows.append((s['id'],name,s['seconds']))
    root=ET.Element('fcpxml',version='1.10')
    sub=ET.SubElement
    resources=sub(root,'resources')
    for i,w,h in [(1,1080,1920),(2,720,1280)]:
        sub(resources,'format',id='r'+str(i),frameDuration='1/30s',width=str(w),height=str(h),colorSpace='1-1-1 (Rec. 709)')
    def asset(id,name,dur,**kw):
        elem=sub(resources,'asset',id=id,name=name,start='0s',duration=str(dur)+'s',**kw)
        sub(elem,'media-rep',kind='original-media',src='./'+name)
    for i,(_,name,dur) in enumerate(rows):
        asset('v'+str(i),name,dur,hasVideo='1',format='r2')
    for k in ('voice','music','sfx'):
        asset(k,k+'.wav',b['duration'],hasAudio='1',audioSources='1',audioChannels='2',audioRate='48000')
    project=sub(sub(sub(root,'library'),'event',name='F2'), 'project',name=b['topic'])
    seq=sub(project,'sequence',format='r1',duration=str(b['duration'])+'s',tcStart='0s',tcFormat='NDF',audioLayout='stereo',audioRate='48k')
    spine=sub(seq,'spine')
    pos=0
    with (tmp/'timeline.csv').open('w',newline='',encoding='utf-8-sig') as f:
        table=csv.writer(f);table.writerow(['shot','source','startFrame','endExclusive','fps'])
        for i,(key,name,dur) in enumerate(rows):
            clip=sub(spine,'asset-clip',ref='v'+str(i),name=name,offset=str(pos)+'s',duration=str(dur)+'s',start='0s')
            if not i:
                for lane,k in enumerate(('voice','music','sfx'),1):
                    sub(clip,'asset-clip',ref=k,name=k,lane='-'+str(lane),offset='0s',start='0s',duration=str(b['duration'])+'s')
            table.writerow([key,name,pos*30,(pos+dur)*30,30])
            pos+=dur
    (tmp/'timeline.fcpxml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+ET.tostring(root,encoding='unicode'),encoding='utf8')
    (tmp/'README.txt').write_text('Internal review only. Import timeline.fcpxml into a fresh 1080 x 1920, 30 fps timeline. Relink to this folder if needed. Add SRT files separately. Keep mix.wav muted when using stems. Clean shots are 720 x 1280. No Resolve import has been performed.','utf8')

