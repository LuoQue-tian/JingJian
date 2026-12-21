-- JingJian MCP managed bridge v1
-- Adapted from saadk408/davinci-resolve-lua-mcp v0.2.0, MIT, Copyright (c) 2026 Saad Khan.
-- MIT License
-- 
-- Copyright (c) 2026 Saad Khan
-- 
-- Permission is hereby granted, free of charge, to any person obtaining a copy
-- of this software and associated documentation files (the "Software"), to deal
-- in the Software without restriction, including without limitation the rights
-- to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
-- copies of the Software, and to permit persons to whom the Software is
-- furnished to do so, subject to the following conditions:
-- 
-- The above copyright notice and this permission notice shall be included in all
-- copies or substantial portions of the Software.
-- 
-- THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
-- IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
-- FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
-- AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
-- LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
-- OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
-- SOFTWARE.
local ROOT=@@JJ_ROOT@@
local function tos(v)
  local ok, s = pcall(tostring, v)
  if ok and type(s) == "string" then return s end
  return "<" .. type(v) .. ">"
end

local function bmd_call(name, ...)
  if type(bmd) == "table" and type(bmd[name]) == "function" then
    local ok, v = pcall(bmd[name], ...)
    if ok then return v end
  end
  return nil
end

local function file_exists(path) return bmd_call("fileexists", path) == true end
-- Fixed operations only. Windows Resolve 21 free does not expose SavePrefs.
-- Only read the presence of empty signal files. Native OTIO is the receipt.
local function bound(st)
    local pm=assert(st.resolve:GetProjectManager())
    local lib=pm:GetCurrentProjectLibrary()
    assert(lib and (lib.ProjectLibraryType=="Local" or lib.ProjectLibraryType=="Disk"))
    local p=assert(pm:GetCurrentProject())
    local t=assert(p:GetCurrentTimeline())
    assert(p:GetName():match("^JJ_%x%x%x%x%x%x%x%x%x%x$") and t:GetName()=="B_Review")
    assert(tonumber(t:GetSetting("timelineFrameRate"))==30)
    local id=p:GetUniqueId().."|"..t:GetUniqueId()
    if st.bound then assert(st.bound==id) else st.bound=id end
    local frames=t:GetEndFrame()-t:GetStartFrame()
    assert(frames>0 and frames<=18000)
    assert(t:GetTrackCount("video")<=12 and t:GetTrackCount("audio")<=12)
    return p,t
end

local function focus(t,shot,anchor)
    assert(shot>=1 and shot<=64 and anchor>=1 and anchor<=3)
    local start=t:GetStartFrame()
    local c=assert(t:GetItemListInTrack("video",1)[shot])
    local a,b=c:GetStart()-start,c:GetEnd()-start
    local marker=assert(t:GetMarkers()[a])
    assert(marker.name:match("^S"..shot.." / %a+ %d+%%$") and b>a)
    local n=anchor==1 and a or (anchor==2 and math.floor((a+b-1)/2) or b-1)
    local f=start+n
    local tc=string.format("%02d:%02d:%02d:%02d",math.floor(f/108000)%24,math.floor(f/1800)%60,math.floor(f/30)%60,f%30)
    assert(t:SetCurrentTimecode(tc))
    assert(t:GetCurrentTimecode()==tc)
end

local function reply(st,path,op,shot,anchor)
    local p,t=bound(st)
    local rendering=p:IsRenderingInProgress()
    local state="ok"
    local job="none"
    if op==5 then
        if rendering or st.resolve:GetCurrentPage()~="edit" or not pcall(focus,t,shot,anchor) then state="seek" end
    elseif op==3 then
        local ok,data=pcall(function()
            local jobs=p:GetRenderJobList() or {}
            local count=#jobs
            if count==0 then return "none" end
            local status=p:GetRenderJobStatus(jobs[count].JobId) or {}
            local desc=tos(status.JobStatus):gsub("[^%a]",""):sub(1,16)
            if desc=="" or desc=="nil" then desc="unknown" end
            return count.."x"..desc.."x"..math.floor(tonumber(status.CompletionPercentage) or -1)
        end)
        job=ok and data or "unknown"
    elseif op~=1 and op~=2 and op~=4 and op~=7 then return end
    local tc=t:GetCurrentTimecode():gsub(":","")
    assert(tc:match("^%d%d%d%d%d%d%d%d$"))
    local version=st.resolve:GetVersionString():gsub("[^%d%.]",""):sub(1,12)
    local page=tos(st.resolve:GetCurrentPage()):gsub("[^%a]",""):sub(1,12)
    local info=table.concat({state,p:GetName():sub(4),tc,t:GetEndFrame()-t:GetStartFrame(),
                    version,page,rendering and "1" or "0",job},"_")
    assert(t:Export(path..info..".otio",st.resolve.EXPORT_OTIO,st.resolve.EXPORT_NONE))
end

local function run()
    local st={resolve=assert(resolve or Resolve())}
    local _,timeline=bound(st)
    local uuid=tos(bmd_call("createuuid")):gsub("[^%w]","")
    assert(#uuid>=8 and #uuid<=40 and type(bmd.wait)=="function" and type(bmd.fileexists)=="function")
    local dir=ROOT.."/"..uuid.."/"
    assert(timeline:Export(ROOT.."/hello-"..uuid..".otio",st.resolve.EXPORT_OTIO,st.resolve.EXPORT_NONE))
    local function number(prefix,bits)
        local n=0
        for i=0,bits-1 do if file_exists(dir..prefix..i) then n=n+2^i end end
        return n
    end
    local last,idle=nil,0
    while idle<9000 do
        bmd.wait(0.2)
        idle=idle+1
        if file_exists(dir.."ready") then
            local id=number("r",24)
            if id~=last and id>0 then
                local op,shot,anchor=number("o",3),number("s",7),number("a",2)
                if file_exists(dir.."ready") and number("r",24)==id then
                    last=id
                    idle=0
                    local path=dir..string.format("r%d-%d-",id,op)
                    local ok=pcall(reply,st,path,op,shot,anchor)
                    if not ok or op==7 then return end
                end
            end
        end
    end
end
run()
