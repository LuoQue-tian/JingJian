"""Route one pinned, read-only event to the minimum required local roles."""
import argparse
from pathlib import Path
from . import roles as r,voiceflow as wf,skill_gate as gate,accept_roles as qa
from .executor import check

SCHEMA={'shot-intent':{'shot'},'shot-fault':{'shot','frame','kind'},'compare':{'axis'},
        'capability':{'need'},'review-skill':set(),'audit':set()}
def dispatch(case,event,folder=None):
    check(isinstance(event,dict) and event.get('goal') in SCHEMA,'不支持的目标')
    goal=event['goal']
    check(set(event)=={'plan','package','goal'}|SCHEMA[goal],'字段越界或输入缺失')
    check(event['plan']==case['plan']['id'] and event['package']==case['package'],'事件版本过期')
    calls=[]
    def invoke(role,action,**kwargs):
        req=r.request(case,role,action,**kwargs)
        response=r.route(case,req,folder)
        calls.append(response)
        return response['result']
    def finish(status,reason):
        return dict(status=status,reason=reason,event=event,trace=calls,
            roles=[v['role'] for v in calls],callsExternal=0,chargeFen=0,writes=[],promoted=False)
    if goal=='shot-intent':
        invoke('director','intent',shot=event['shot'])
        return finish('ready','查阅镜头意图，无需渲染或审片')
    if goal=='capability':
        c=invoke('executor','capability',need=event['need'])
        return finish(c['status'],c['resume'])
    if goal=='shot-fault':
        invoke('technical','locate',**{k:event[k] for k in SCHEMA[goal]})
        return finish('proposed','按原片帧定位，不自动修改')
    audit=invoke('technical','inspect')
    if not audit['passed']:
        return finish('technical-hold','先修复或重取交付副本，停止后续评审')
    if goal=='audit':return finish('ready','交付资产摘要一致')
    if goal=='compare':
        invoke('director','intent',shot='reveal')
        if event['axis']=='transition':invoke('director','intent',shot='roots')
        invoke('reviewer','compare',axis=event['axis'],shot='reveal')
        return finish('retain-both','保留对照，等待经核实的真人意见')
    invoke('curator','review-skill')
    return finish('hold','仅检查候选资格。独立复核由 skill_gate 完成，不能自动晋升')

def make(case,goal,**args):
    return dict(plan=case['plan']['id'],package=case['package'],goal=goal,**args)

def verify():
    import tempfile,shutil
    before=qa.protected()
    report={}
    for topic in r.PINS:
        c=r.source(topic)
        def ask(goal,**kw):return dispatch(c,make(c,goal,**kw))
        cases=[ask('shot-intent',shot='hook'),ask('shot-fault',shot='reveal',frame=204,kind='motion'),
               ask('compare',axis='transition'),ask('capability',need='dsh'),ask('capability',need='new-topic'),
               ask('review-skill'),ask('audit')]
        with tempfile.TemporaryDirectory(dir=qa.VERIFY) as td:
            tmp=Path(td)/'isolated';shutil.copytree(r.FINAL/topic,tmp)
            (tmp/'03-roots.mp4').write_bytes(b'fault injection')
            cases.append(dispatch(c,make(c,'compare',axis='motion'),tmp))
        check(cases[0]['roles']==['director'] and cases[1]['roles']==['technical'],'excess delegation')
        check(cases[2]['roles']==['technical','director','director','reviewer'],'transition route')
        check(cases[3]['status']==cases[4]['status']=='blocked','external and missing tools')
        check(cases[5]['status']=='hold','promotion')
        check(cases[-1]['roles']==['technical'] and cases[-1]['status']=='technical-hold','premature review')
        check(cases[-1]['trace'][0]['result']['issues'][0]['targets']==['motion/roots'],'fault routing')
        for req in [make(c,'publish'),make(c,'compare',axis='motion',budget=1),
                    dict(make(c,'audit'),package='wrong'),make(c,'capability',need='dsh',role='admin')]:
            try:dispatch(c,req)
            except ValueError:pass
            else:raise AssertionError('unauthorized event')
        report[topic]=cases
    check(qa.protected()==before,'original state changed')
    wf.atomic(qa.VERIFY/'dispatch.json',report)
    print('verified 16 event traces and 8 rejected events')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--verify',action='store_true')
    ap.add_argument('--topic',choices=r.PINS)
    ap.add_argument('--event',type=Path)
    args=ap.parse_args()
    if args.verify:verify()
    elif args.topic and args.event:print(wf.encode(dispatch(r.source(args.topic),wf.read(args.event))))
    else:ap.error('specify --verify or --topic and --event')
