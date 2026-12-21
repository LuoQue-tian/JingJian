"""End-to-end local HTTP smoke test using a separate worker and disposable test data."""
import http.client, json, re, time, threading, tempfile
from pathlib import Path
from . import jobs, taskboard, voiceflow as wf

def main():
    with tempfile.TemporaryDirectory(dir=jobs.ROOT) as tmp:
        root=Path(tmp)
        q=jobs.Queue(root)
        with taskboard.serve(q,0) as server:
            host='127.0.0.1:'+str(server.server_port)
            headers={}
            def api(path,d=None):
                from contextlib import closing
                with closing(http.client.HTTPConnection(host,timeout=15)) as c:
                    c.request('GET' if d is None else 'POST',path,json.dumps(d) if d else None,headers)
                    res=c.getresponse()
                    raw=res.read()
                    jobs.check(res.status==200,(res.status,raw[:120]))
                    return raw.decode() if path=='/' else json.loads(raw)
            t=threading.Thread(target=server.serve_forever,daemon=True)
            t.start()
            try:
                token=re.search(r"const token='([0-9a-f]{48})'",api('/'))[1]
                headers.update({'X-P2-Token':token,'Origin':'http://'+host,'Content-Type':'application/json'})
                state=api('/api/state')
                base=dict(project='quiz',base='original',source=state['projects']['quiz']['source'])
                payload=dict(base,edits=[dict(key='music',value=-1.25)])
                key=api('/api/plan',payload)['id']
                payload.update(plan=key)
                states=[]
                for i in range(2):
                    jobs.check(api('/api/submit',payload)['id']==key,'duplicate')
                states.append(api('/api/state')['tasks'][key]['status'])
                q.start()
                try:
                    for _ in range(300):
                        # Reopen with a new HTTP connection for each state read.
                        state=api('/api/state')
                        entry=state['tasks'][key]
                        if states[-1]!=entry['status']:states.append(entry['status'])
                        if entry['status'] in ('ready','failed'):break
                        time.sleep(.15)
                    jobs.check(entry['status']=='ready' and len(state['tasks'])==1,entry['error'])
                    jobs.check('picture' not in entry['result']['stages'],'Expected video stream copy')
                    jobs.check(api('/api/switch',dict(base,id=key))['active']==key,'switch')
                finally:q.close()
            finally:server.shutdown();t.join()
        reopened=jobs.Queue(root)
        jobs.check(reopened.view()['projects']['quiz']['active']==key,'Version did not survive reopen')
        jobs.check(reopened.action('undo',dict(project='quiz',base=key))['active']=='original','undo')
        out=dict(id=key,states=states,submissions=2,tasks=1,cache=entry['result']['stages'],
                 progress=[x['percent'] for x in map(json.loads,(root/'events.jsonl').read_text('utf8').splitlines()) if x['event']=='progress'],
                 restored=True,files_persisted=True,output_sha256=entry['result']['files']['mp4']['sha'])
        wf.atomic(jobs.ROOT/'verification/worker.json',out)
        print(wf.encode(out))
if __name__=='__main__':main()

