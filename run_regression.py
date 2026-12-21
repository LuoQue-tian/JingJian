"""Use the original evidence (including absolute Resolve URLs) strictly for reading."""
from pathlib import Path
import os,sys,unittest
source=Path(sys.argv.pop(1)).resolve()
def guard(event,args):
    if event=='open' and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
        paths=args[:1]
    elif event in ('os.mkdir','os.remove','os.rmdir','os.chmod','os.rename','os.utime','os.link','os.symlink'):
        paths=args[:2] if event in ('os.rename','os.link','os.symlink') else args[:1]
    else:return
    for p in paths:
        if isinstance(p,(str,bytes)) and Path(os.fsdecode(p)).resolve().is_relative_to(source):
            raise PermissionError('Read-only evidence: '+str(p))
sys.addaudithook(guard)
from pipeline import (executor,roles,blind_studies,master_qc,offline_draft,accept_rehearsal,
                      picture,resolve_bridge,studio,voiceflow)
p=source/'pipeline'
executor.FIXTURES=p/'plan-work/verification/snapshots'
roles.RELEASE=p/'run-work/verification/release'
roles.FINAL=roles.RELEASE/'final'
roles.SKILL=source/'skills/shot-style-review/SKILL.md'
blind_studies.WORK=p/'role-work/studies'
master_qc.ROOT=offline_draft.G1=p/'master-work'
accept_rehearsal.VERIFY=p/'rehearsal-work/verification'
picture.ROOT=p/'timeline-work'
resolve_bridge.ROOT=p/'resolve-work'
studio.ROOT=p/'studio-work'
voiceflow.FINE=source/'production/fine'
if __name__=='__main__':
    tests=unittest.defaultTestLoader.loadTestsFromNames(['pipeline.'+t.stem for t in sorted(Path('pipeline').glob('test_*.py'))])
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful())
