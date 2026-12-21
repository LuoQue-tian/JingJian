"""Minimal local stdio client used by the desk, with a bounded lifetime."""
import json
import re
import subprocess
import sys
from threading import Timer
from . import resolve_link as link

COMMANDS={
    '检查连接':'resolve_status','核对分轨':'audit_tracks','镜头清单':'list_shots',
    '渲染进度':'render_status','离线示例':'inspect_example','断开连接':'disconnect',
    '审片自检':'preflight','核对单轨':'audit_pair'}
ALIASES={'检查分轨':'核对分轨','检查轨道':'核对分轨','渲染好了吗':'渲染进度',
         '现在渲染好了吗':'渲染进度','查看镜头':'镜头清单','连接达芬奇':'检查连接'}
ANCHORS={'开头':'start','中间':'middle','末尾':'end','结尾':'end','最后一帧':'end'}


def intent(text):
    s=text.strip().rstrip('？?。')
    s=ALIASES.get(s,s)
    if s in COMMANDS:return COMMANDS[s],{}
    m=re.fullmatch(r'(?:请)?(?:跳到|定位到?|转到)第([1-9][0-9]?|[一二三四五六七八九十])(?:个)?镜头?(开头|中间|末尾|结尾|最后一帧)',s)
    if m:
        shot=int(m[1]) if m[1].isdigit() else '一二三四五六七八九十'.index(m[1])+1
        if shot<=64:return 'focus_shot',dict(shot=shot,anchor=ANCHORS[m[2]])
    raise ValueError('请使用上方命令，或输入「跳到第二镜末尾」。一次只执行一条。')


def call(name,args,*,exe=None):
    command=([str(exe or link.BASE/'mcp/JingJianMCP.exe')] if exe or getattr(sys,'frozen',False)
             else [sys.executable,'-B','-m','pipeline.resolve_mcp'])
    cwd=None if len(command)==1 else link.BASE.parent
    with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,
                          stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        timer=Timer(25 if name=='preflight' else 12,proc.kill)
        timer.start()
        def send(method,params,key=None):
            msg=dict(jsonrpc='2.0',method=method,params=params)
            if key is not None:msg['id']=key
            proc.stdin.write(json.dumps(msg).encode()+b'\n')
            proc.stdin.flush()
            if key is None:return
            line=proc.stdout.readline(1024*1024)
            if not line:raise ValueError('MCP 服务无响应，请检查安装包是否完整')
            resp=json.loads(line)
            if resp.get('id')!=key or 'result' not in resp:raise ValueError('MCP 请求失败')
            return resp['result']
        try:
            hello=send('initialize',dict(protocolVersion='2025-06-18',capabilities={},
                       clientInfo=dict(name='JingJian',version='0.4.0')),1)
            if hello.get('protocolVersion')!='2025-06-18' or hello['serverInfo']['name']!='jingjian-resolve':
                raise ValueError('MCP 版本不匹配')
            send('notifications/initialized',{})
            def tool(key,method):
                res=send('tools/call',dict(name=method,arguments=args),key)
                data=res['content'][0]['text']
                if res.get('isError'):raise ValueError(data)
                return json.loads(data)
            if name!='preflight':return tool(2,name)
            a=tool(2,'audit_tracks')
            b=tool(3,'list_shots')
            c=tool(4,'render_status')
            if any(len({r[k] for r in (a,b,c)})!=1 for k in ('project','timeline','frames','video','audio')):
                raise ValueError('审片期间工程或轨道发生变化，请重新检查')
            return dict(a,shots=b['shots'],jobs=c['jobs'],job_count=c['job_count'],rendering=c['rendering'])
        finally:
            proc.stdin.close()
            try:proc.wait(timeout=2)
            except subprocess.TimeoutExpired:proc.kill()
            timer.cancel()
