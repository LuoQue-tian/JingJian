"""Resolve 21 local handoff. No shell, no project chosen by model, no external scripting setting."""
from pathlib import Path
import shutil
import json
import os
from uuid import uuid4
from . import cut_media as media
from .desk_core import check
from . import layers

MENU='JingJian Review'
MAGIC='-- JingJian review v02 / managed / local\n'
DEFAULT={'motion':'still','zoom':100,'role':'','note':''}


def validate(d):
    check(type(d) is dict and d.keys()==DEFAULT.keys(),'镜头调整格式有误')
    check(d['motion'] in ('still','push','pull','focus') and type(d['zoom']) is int
          and 100<=d['zoom']<=115,'运镜超出范围')
    for k,limit in [('note',160),('role',24)]:
        v=d[k]
        check(type(v) is str and len(v)<=limit and (not v or v.isprintable()),'角色或反馈不合法')
    check((d['motion']=='still')==(d['zoom']==100),'运镜和比例不匹配')


def quote(value):
    return '"'+''.join('\\%03d'%n for n in value.encode('utf8'))+'"'


def prepare(folder,sources,rows,render=True,*,add_menu=False):
    # Native A/B references the same copies. All commands and paths come from this adapter.
    check(0<len(rows)<=64,'需要 1–64 个镜头')
    from .cut_project import valid
    valid(rows,sources)
    folder=Path(folder).resolve()
    check(not str(folder).startswith('\\\\'),'请选择本机文件夹')
    key=uuid4().hex[:10]
    job=folder/('JJ_'+key)
    files={}
    for c in rows:
        i=c['source']
        if i in files:continue
        src=sources[i]
        media.verify(src)
        v,a,_=media.probe(src['path'])
        check(v.get('avg_frame_rate')==v.get('r_frame_rate')=='30/1' and
              int(v.get('nb_frames',0))==src['frames'],'本版达芬奇直连限 30 fps 恒帧率 MP4，未自动转码')
        check(not v.get('tags',{}).get('timecode') or v['tags']['timecode']=='00:00:00:00','当前仅支持零起始源时间码')
        check(not a or (int(a['sample_rate'])==48000 and int(a['channels'])<=2),
              '本版达芬奇直连限 48 kHz 单声道或双声道')
        files[i]=dict(name=f'media-{i:02}.mp4',sha=src['sha'],audio=bool(a))
    if any('layers' in sources[i] for i in files):
        check(len(files)==1,'分层镜头请独立交接')
    job.mkdir()
    layer_id=layers.copy_to(sources,rows,job)
    inputs=[]
    for i,s in files.items():
        dst=job/s['name']
        shutil.copyfile(sources[i]['path'],dst)
        check(media.digest(dst)==s['sha'],'源片副本校验失败')
        inputs.append('['+str(i+1)+']='+quote(s['name']))
    w,h=media.shape(sources[rows[0]['source']])
    if w* h<1280*720:w,h=((1920,1080) if w>=h else (1080,1920))
    shots=[]
    for c in rows:
        d=c.get('review',DEFAULT)
        validate(d)
        check(d['motion'] not in ('push','pull') or c['b']-c['a']>=13,'缩短后的运镜不足 13 帧，请先改成静止')
        shots.append('{%d,%d,%d,%s,%s,%d,%s}'%(c['source']+1,c['a'],c['b'],
                      'true' if files[c['source']]['audio'] else 'false',
                      quote(d['motion']),d['zoom'],quote(d['role']+' '+d['note'])))
    tracks='{'+','.join(map(quote,layers.TRACKS))+'}' if layer_id else 'nil'
    header=(MAGIC+f'local name="JJ_{key}"\nlocal dir='+quote(job.as_posix()+'/')+
            f'\nlocal width,height={w},{h}\nlocal render='+('true' if render else 'false')+
            '\nlocal tracks='+tracks+'\nlocal files={'+','.join(inputs)+'}\nlocal shots={'+','.join(shots)+'}\n')
    lua=job/'Review.lua'
    lua.write_text(header+SCRIPT,encoding='utf8',newline='\n')
    info=dict(project='JJ_'+key,files=files,rows=rows,frames=sum(c['b']-c['a'] for c in rows),
              fps=30,layers=layer_id,size=[w,h],script=media.digest(lua),render=render)
    (job/'review.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
    if add_menu:_install((header+SCRIPT).encode('utf8'))
    return job


def _install(body):
    menu=Path(os.environ['APPDATA'])/'Blackmagic Design/DaVinci Resolve/Support/Fusion/Scripts/Utility'
    menu.mkdir(parents=True,exist_ok=True)
    path=menu/(MENU+'.lua')
    check(not path.is_symlink() and (not path.exists() or path.read_bytes().startswith(MAGIC.encode())),
          '检测到同名的其他脚本，已保留')
    temp=path.with_suffix('.'+uuid4().hex+'.tmp')
    temp.write_bytes(body)
    os.replace(temp,path)
    return path


SCRIPT=r'''
local r=resolve or Resolve()
local function push(item,s)
    if s[5]=="still" then return end
    local scale=s[6]/100
    if s[5]=="focus" then
        assert(item:SetProperties({TransformEnabled=true,ZoomGang=true,ZoomX=scale,ZoomY=scale}),"zoom")
        assert(math.abs(item:GetProperties().ZoomX-scale)<0.001,"zoom readback")
        return
    end
    local comp=assert(item:AddFusionComp(),"no Fusion")
    local a=comp:GetAttrs()
    local first,last=a.COMPN_RenderStart,a.COMPN_RenderEnd
    local input=assert(comp:FindTool("MediaIn1"),"no MediaIn")
    local output=assert(comp:FindTool("MediaOut1"),"no MediaOut")
    local tr=assert(comp:AddTool("Transform",-32768,-32768),"Transform")
    tr:ConnectInput("Input",input.Output)
    output:ConnectInput("Input",tr.Output)
    tr.Size=comp:BezierSpline()
    for i=0,12 do
        local t=i/12
        local u=t*t*t*(10+t*(-15+6*t))
        if s[5]=="pull" then u=1-u end
        tr.Size[first+math.floor((last-first)*t+0.5)]=1+(scale-1)*u
    end
    local x,y=tr:GetInput("Size",first),tr:GetInput("Size",last)
    assert(math.abs(math.abs(y-x)-(scale-1))<0.001,"curve readback")
end
local function main()
    local pm=assert(r:GetProjectManager())
    local lib=pm:GetCurrentProjectLibrary()
    assert(lib and (lib.ProjectLibraryType=="Local" or lib.ProjectLibraryType=="Disk"),"local library only")
    for _,v in pairs(pm:GetProjectListInCurrentFolder() or {}) do assert(v~=name,"already processed") end
    local old=pm:GetCurrentProject()
    if old then
        local n=old:GetName()
        assert((n=="JJ_Inbox" or n=="Untitled Project" or n=="未命名项目" or n=="未命名项目 1") and old:GetTimelineCount()==0,"open blank untitled project")
        local bin=old:GetMediaPool():GetRootFolder()
        assert(#(bin:GetClipList() or {})==0 and #(bin:GetSubFolderList() or {})==0 and #(old:GetRenderJobList() or {})==0,"not empty")
    end
    local p=assert(pm:CreateProject(name),"new local project")
    assert(p:GetName()==name and p:GetTimelineCount()==0)
    p:SetSetting("timelineFrameRate","30")
    p:SetSetting("timelineResolutionWidth",tostring(width))
    p:SetSetting("timelineResolutionHeight",tostring(height))
    local pool=p:GetMediaPool()
    local clips={}
    for i,f in pairs(tracks or files) do
        clips[i]=assert(pool:ImportMedia({dir..f})[1],"media missing")
    end
    local function timeline(label,adjust)
        local t=assert(pool:CreateEmptyTimeline(label),"timeline")
        p:SetCurrentTimeline(t)
        assert(tonumber(t:GetSetting("timelineFrameRate"))==30,"fps")
        local base=t:GetStartFrame()
        if tracks then
            for j,f in ipairs(tracks) do
                local kind=j<=5 and "video" or "audio"
                local idx=j<=5 and j or j-5
                if idx>t:GetTrackCount(kind) then
                    if kind=="audio" then assert(t:AddTrack(kind,"stereo"),"audio track")
                    else assert(t:AddTrack(kind),"video track") end
                end
                t:SetTrackName(kind,idx,f)
            end
        end
        local pos=0
        for i,s in ipairs(shots) do
            local len=s[3]-s[2]
            local function put(kind,channel,source)
                local data={mediaPoolItem=clips[source or s[1]],trackIndex=channel or 1,recordFrame=pos+base,mediaType=kind,
                            startFrame=s[2],endFrame=s[3]}
                local item=assert(pool:AppendToTimeline({data})[1],"append")
                assert(item:GetStart()==pos+base and item:GetEnd()==pos+base+len,"length "..i.." "..kind)
                return item
            end
            if tracks then
                for j=1,8 do
                    local item=put(j<=5 and 1 or 2,j<=5 and j or j-5,j)
                    if j<=5 then
                        assert(item:GetSourceStartFrame()==s[2] and item:GetSourceEndFrame()==s[3],"source "..i.." "..j)
                    end
                    if adjust and j==1 then
                        push(item,{nil,nil,nil,nil,s[5],100+(s[6]-100)*0.4})
                    elseif adjust and j==2 then push(item,s) end
                end
            else
                local v=put(1)
                assert(v:GetSourceStartFrame()==s[2] and v:GetSourceEndFrame()==s[3],"source "..i)
                if s[4] then t:SetClipsLinked({v,put(2)},true) end
                if adjust then push(v,s) end
            end
            if adjust then
                t:AddMarker(pos,"Green","S"..i.." / "..s[5].." "..s[6].."%",s[7],1)
            end
            pos=pos+len
        end
        assert(t:GetEndFrame()==base+pos,"timeline length")
        assert(pm:SaveProject(),"save")
        assert(t:Export(dir..label..".otio",r.EXPORT_OTIO,r.EXPORT_NONE),"OTIO")
        return t
    end
    timeline("A_Source",false)
    local t=timeline("B_Review",true)
    p:SetCurrentTimeline(t)
    if tracks then pm:ExportProject(name,dir.."Editable.drp",false) end
    if render then
        local ok=p:SetCurrentRenderFormatAndCodec("mp4","H264")
        if not ok then
            for k,v in pairs(p:GetRenderCodecs("mp4") or {}) do
                if string.find(string.lower(tostring(k).." "..tostring(v)),"264") then
                    ok=p:SetCurrentRenderFormatAndCodec("mp4",v)
                    if ok then break end
                end
            end
        end
        assert(ok,"H264 unavailable")
        p:SetCurrentRenderMode(1)
        assert(p:SetRenderSettings({SelectAllFrames=true,TargetDir=dir,CustomName="ResolveReview",ExportVideo=true,
             ExportAudio=true,FormatWidth=width,FormatHeight=height,FrameRate=30}),"render settings")
        local job=assert(p:AddRenderJob(),"render job")
        assert(p:StartRendering({job},false),"render start")
    end
    print("JJ OK",name)
end
local ok,err=pcall(main)
if not ok then
    print("JJ STOP",name,err)
    pcall(function()
        local f=io.open(dir.."error.txt","w")
        if f then f:write(tostring(err)) f:close() end
    end)
end
'''


def returned(job,sources,rows):
    """Validate both edits before using Resolve output as a monitor source."""
    job=Path(job)
    check(not str(job).startswith('\\\\'),'请选择本机返片文件夹')
    def read(file):
        path=job/file
        check(path.is_file() and path.stat().st_size<16*1024**2,'等待达芬奇生成 '+file)
        return json.loads(path.read_text('utf-8-sig'))
    info=read('review.json')
    check(info['rows']==rows and info['project']==job.name,'反馈或片段已变，请选对应版本')
    for i in {c['source'] for c in rows}:
        media.verify(sources[i])
        check(info['files'][str(i)]['sha']==sources[i]['sha'] and
              media.digest(job/f'media-{i:02}.mp4')==sources[i]['sha'],'素材版本已变化')
    layers.check_job(job,sources,rows,info)
    total=sum(c['b']-c['a'] for c in rows)
    for label in ('A_Source','B_Review'):
        data=read(label+'.otio')
        check(data['name'] in ('',label) and (label!='A_Source' or not data['tracks']['markers']),'原剪与返片轨道不匹配')
        if info.get('layers'):layers.check_tracks(data,rows)
        for key in (() if info.get('layers') else ('Video','Audio')):
            clips=[c for t in data['tracks']['children'] if t['kind']==key
                   for c in t['children'] if c['OTIO_SCHEMA'].startswith('Clip.')]
            expected=[c for c in rows if key=='Video' or sources[c['source']]['audio']]
            check(len(clips)==len(expected),'轨道片段数不匹配')
            for c,item in zip(expected,clips):
                s=item['source_range']
                check(item['name']==f"media-{c['source']:02}.mp4" and
                      s['start_time']['rate']==s['duration']['rate']==30 and
                      s['start_time']['value']==c['a'] and s['duration']['value']==c['b']-c['a'],
                      '源片或切点不一致')
        if label=='B_Review':
            marks=data['tracks']['markers']
            check(len(marks)==len(rows),'返片标记不完整')
            pos=0
            for i,(c,mark) in enumerate(zip(rows,marks),1):
                d=c.get('review',DEFAULT)
                check(mark['name']==f"S{i} / {d['motion']} {d['zoom']}%" and
                      mark['marked_range']['start_time']['value']==pos,'返片运镜标记不一致')
                pos+=c['b']-c['a']
    path=job/'ResolveReview.mp4'
    check(path.is_file(),'等待达芬奇完成渲染')
    v,a,_=media.probe(path)
    check(v['codec_name']=='h264' and v.get('avg_frame_rate')=='30/1' and
          int(v.get('nb_frames',0))==total and [v['width'],v['height']]==info['size'],'返片尺寸或帧数不匹配')
    if any(sources[c['source']]['audio'] for c in rows):
        check(a and int(a['sample_rate'])==48000 and abs(float(a['duration'])-total/30)<.035,'返片声音缺失或时长异常')
    return media.inspect(path)
