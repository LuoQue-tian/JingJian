"""Real task integration in an isolated queue. Simulate one transitory encoder failure."""
from pathlib import Path
from unittest.mock import patch
import json, threading, re
from http.client import HTTPConnection
from . import jobs, taskboard, voiceflow as wf

def run(root):
    q=jobs.Queue(root)
    project='quiz'
    src=q.source(project)
    base=dict(project=project,base='original',source=src.hash)
    line=src.meta['cues'][0]
    frame=round((line['start']+.25)*30)
    shot=src.meta['shots'][0]
    doc=dict(format='shot-notes-1',notes=[dict(project=project,sha256=src.meta['sha256'],version=src.meta['version'],
        shot=shot['id'],frame=frame,offset=frame-shot['start'],visual=shot['key'],text='中文=透明的玻璃，能看清细节。')])
    notes=q.action('notes',dict(base,doc=doc))
    payload=dict(base,edits=notes['edits']+[dict(key='grade/pair',value=1.06),dict(key='music',value=-1.5)])
    preview=q.action('plan',payload)
    key=preview['id']
    payload['plan']=key
    check=jobs.check
    task=lambda:q.view()['tasks'][key]
    if key not in q.state['tasks']:
        q.action('submit',payload)
        q.action('submit',payload)
        check(len(q.state['tasks'])==1,'Duplicate')
        original=jobs.pic.command
        def fail_once(tmp,*args):
            if args[-1]=='episode.mp4':raise OSError('controlled failure before mux')
            original(tmp,*args)
        with patch.object(jobs.pic,'command',side_effect=fail_once):q.run_one()
        check(task()['status']=='failed' and 'controlled failure' in task()['error'],task()['error'])
        check(q.state['projects'][project]['active']=='original','Active moved during failure')
        q.action('retry',dict(project=project,id=key))
        q.run_one()
    r=task()
    check(r['status']=='ready',r['error'])
    check(r['result']['stages']['picture'] and r['result']['stages']['audio'],'Did not resume cached stages')
    with taskboard.serve(q,0) as server:
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        host='127.0.0.1:'+str(server.server_port)
        def http(method,url,body=None,headers=None,expected=200):
            c=HTTPConnection(host,timeout=20)
            c.request(method,url,json.dumps(body) if body else None,headers or {})
            x=c.getresponse();data=x.read();c.close()
            check(x.status==expected,(url,x.status,data[:200]))
            return data
        try:
            page=http('GET','/').decode()
            token=re.search(r"const token='([0-9a-f]{48})'",page)[1]
            headers={'Origin':'http://'+host,'X-P2-Token':token,'Content-Type':'application/json'}
            http('POST','/api/submit',payload,{},403)
            check(json.loads(http('POST','/api/submit',payload,headers))['id']==key,'HTTP dedup')
            check(len(http('GET','/media/quiz/'+key+'/mp4',headers={'Range':'bytes=0-511'},expected=206))==512,'range')
            check('透明的玻璃' in http('GET','/download/quiz/'+key+'/zh').decode(),'subtitle')
            http('POST','/api/switch',dict(base,id=key),headers)
            check(json.loads(http('GET','/api/state'))['projects'][project]['active']==key,'switch')
            http('POST','/api/submit',payload,headers,400)
            http('POST','/api/undo',dict(project=project,base=key),headers)
            check(json.loads(http('GET','/api/state'))['projects'][project]['active']=='original','Undo')
        finally:server.shutdown();t.join()
    q=jobs.Queue(root)
    check(task()['status']=='ready' and q.state['projects'][project]['active']=='original','Not durable')
    result=dict(project=project,id=key,attempts=r['attempt'],active='original',progress=[e['percent'] for e in
       map(json.loads,(root/'events.jsonl').read_text('utf8').splitlines()) if e['event']=='progress' and e['id']==key],
       hash=r['result']['files']['mp4']['sha'],checks=['notes','dedup','fail-before-mux','retry','reuse','csrf','range','subtitle','switch','stale','undo','reopen'])
    wf.atomic(root/'verified.json',result)
    print(wf.encode(result))
if __name__=='__main__':run(jobs.ROOT/'verification')

