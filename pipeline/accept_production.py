"""Two unrelated structured inputs, restart and one-line edit, producing local evidence."""
from pathlib import Path
import copy,sys
from . import agent_production as ag,voiceflow as wf
from .executor import check
ROOT=ag.ROOT
def stats(r):
    return dict(run=r['run'],plan=r['plan'],topic=r['topic'],duration=r['duration'],layout=r['layout'],status=r['status'],
        package=r.get('package'),nodes=len(r['nodes']),hits=sum(x['status']=='hit' for x in r['nodes']),
        executed=[x['id'] for x in r['nodes'] if x['status']!='hit'])
def main():
    examples=wf.read(wf.HOME/'agent-examples.json')
    if '--pause' in sys.argv:
        paused=ag.run(examples[0],stop=6)
        check(paused['status']=='paused','暂停状态异常')
        wf.atomic(ROOT/'pause.json',stats(paused))
        return
    report={'pause':wf.read(ROOT/'pause.json'),'results':[]}
    for i,s in enumerate(examples):
        full=ag.run(s)
        check(full['status']=='ready' and not full['publishable'] and not full['resolveImported'],'状态异常')
        if i==0:check(full['run']==report['pause']['run'] and full['nodes'][:6] and all(x['status']=='hit' for x in full['nodes'][:6]),'跨进程恢复失败')
        again=ag.run(s)
        check(all(x['status']=='hit' for x in again['nodes']),'复跑未完全复用')
        report['results'].append(dict(first=stats(full),repeat=stats(again)))
    changed=copy.deepcopy(examples[0]);changed['lines'][1][1]='它挡住了月亮。'
    edit=stats(ag.run(changed))
    check(set(edit['executed'])=={'caption/s02','subtitles','assembly','review','handoff'},'重建范围异常')
    report['edit']=edit
    wf.atomic(ROOT/'acceptance.json',report)
    print('AGENT-PASS',[(x['first']['topic'],x['first']['duration'],x['repeat']['hits']) for x in report['results']],edit['executed'])
if __name__=='__main__':main()
