"""Verify the final isolated packages and make portable local zip copies."""
import json,zipfile
from pathlib import Path
from . import executor as ex, voiceflow as wf, picture as pic
from .executor import check
root=ex.ROOT/'verification'/'release'

def main():
    result=wf.read(root/'accept.json')
    resume=result['firstResume']
    check(len(resume['paused']['built'])==12 and resume['resumed']['hits']==12,'break evidence')
    report={}
    from html.parser import HTMLParser
    import shutil
    shutil.copyfile(wf.HOME/'execution-review.html',root/'Review.html')
    for name,key in ex.ORIGINAL.items():
        folder=root/'final'/name
        p=result['topics'][name]
        check(p['warm']['hits']==31,'warm result')
        for t in p['trials'].values():
            check(t['expected']==t['actual']==t['receipts']['built'] and t['receipts']['hits']==26 and t['rollback'],'branch')
        check(ex.inventory(folder)==wf.read(folder/'receipt.json')['files'],'hand-off files')
        check(wf.digest(folder/(name+'.mp4'))==p['media']['sha256'],'delivery')
        check(wf.read(root/(name+'.json'))['plan']==key,'selected plan')
        pic.command(root,'-ss','8.6','-i',folder/(name+'.mp4'),'-frames:v','1','-vf','scale=540:960','-q:v','2',name.lower()+'.jpg')
        pic.command(root,'-sseof','-1.15','-i',folder/(name+'.mp4'),'-frames:v','1','-vf','scale=450:800','-q:v','2',name.lower()+'-recall.jpg')
        package=root/'final'/(name+'.zip')
        if not package.exists():
            with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
                for f in sorted(folder.iterdir()):z.write(f,name+'/'+f.name)
                z.write(root/'runs'/key/'snapshot.json',name+'/plan.json')
        with zipfile.ZipFile(package,'r') as z:
            check(not z.testzip() and len(z.namelist())==len(list(folder.iterdir()))+1,'archive')
        report[name]=dict(package=wf.digest(package),video=wf.digest(folder/(name+'.mp4')),bytes=package.stat().st_size)
    expected=wf.read(ex.pl.ROOT/'verification'/'live.json')
    for k,d in [('e1','task-work'),('e2','draft-work')]:
        check(wf.digest(wf.HOME/d/'queue.json')==expected[k].lower(),'existing queue changed')
    for ident,sha in zip(['81fd2b26893c1d7a9c78','c077bbf4f5e2399ad284'],expected['originals'],strict=True):
        check(wf.digest(pic.ROOT/'deliver'/ident/'episode.mp4')==sha.lower(),'original changed')
    regression=(root.parent/'regression.txt').read_text('utf-8-sig')
    check('Ran 133 tests' in regression and 'OK' in regression,'regression')
    wf.atomic(root/'delivery.json',dict(packages=report,tests=133,formalQueuesUnchanged=True,originalsUnchanged=True,
         hashes=expected['originals'],e1=expected['e1'],e2=expected['e2'],humanReview='pending',resolveImport='not run'))
    class Links(HTMLParser):
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if tag=='video':check('muted' in a and 'autoplay' not in a,'unexpected playback')
            for name in ('href','src','poster'):
                if name in a:check((root/a[name]).is_file(),'missing '+a[name])
    Links().feed((root/'Review.html').read_text('utf8'))
    print(report)
if __name__=='__main__':main()
