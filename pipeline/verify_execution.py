"""Reproducible first run with a fresh interpreter after the 12th task."""
import sys,subprocess
from . import executor as ex, voiceflow as wf, planner as pl, accept_execution as qa

def main():
    root=qa.root
    if sys.argv[1:]==['--first-leg']:
        result=ex.run(qa.store,ex.ORIGINAL['Resilient'],root,12)
        wf.atomic(root/'pause.json',result)
        return
    if not (root/'pause.json').exists():
        subprocess.run([sys.executable,'-B','-m','pipeline.verify_execution','--first-leg'],check=True,cwd=wf.HOME.parent)
    if not (root/'resumed.json').exists():
        result=ex.run(qa.store,ex.ORIGINAL['Resilient'],root)
        wf.atomic(root/'resumed.json',result)
    qa.run()
if __name__=='__main__':main()
