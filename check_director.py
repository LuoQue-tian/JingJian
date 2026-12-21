"""Real hidden Tk actions, real offline media and simulated model text only."""
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch
import tkinter as tk
from pipeline.director_desk import Director, sb
from pipeline.quick_edit import Draft

ROOT = Path(__file__).parent/'bench'/'director'
OUT = Path(__file__).parent/'docs/video-agent/r42'
CASES = {
    'Trio': ('beat',[
        ('How many peaks do you see?', '你看到了几个波峰？','Count them','三个独立波峰','数出三个元素'),
        ('A trio is a group of three.', '三个凑成一组。','A group of three','画面中共有三个波峰','抽象出组合概念'),
        ('The three peaks form a trio.', '三个波峰组成一组。','Together','自拟例句','把词放回画面')]),
    'Cloak': ('veil',[
        ('Watch the cloud drift in.', '看这片云飘过来。','Here comes a cloud','云朵从左侧进入','建立遮挡预期'),
        ('To cloak is to hide.', '这里的意思是遮住。','Hide from view','云停在月亮前','用动作解释动词'),
        ('Clouds can cloak the moon.', '云可以遮住月亮。','Behind a cloud','自拟例句','离开遮挡后唤起记忆')])
}


def invoke(widget):
    widget.invoke()
    start = monotonic()
    while desk.busy:
        window.update()
        sleep(.025)
        assert monotonic()-start < 600
    assert not errors, errors
    print(desk.status.cget('text'),flush=True)


def trial(word):
    desk.theme.set('用一段动画讲清楚 '+word)
    if word=='Orbit':
        invoke(desk.local)
    else:
        assert word.lower() not in sb.WORDS
        mode, rows = CASES[word]
        data = dict(word=word,style=mode,shots=[dict(zip(sb.FIELDS,(*r,'无'))) for r in rows])
        with patch('tkinter.messagebox.askokcancel',return_value=True), \
             patch.object(sb.cloud,'request_json',return_value=data) as model:
            invoke(desk.cloud)
            model.assert_called_once()
    assert desk.draft['word']==word
    assert not desk.approved and desk.make['state']=='disabled'
    invoke(desk.history_button)
    assert not desk.approved and desk.draft['word']==word
    for v,box in desk.flags.values():
        box.invoke()
    assert desk.make['state']=='normal'
    desk.values['zh'].set({'Orbit':'跟着这颗金点走。','Trio':'能数出几个波峰？','Cloak':'看，一片云飘来了。'}[word])
    assert desk.make['state']=='disabled'
    invoke(desk.save)
    assert set(desk.approved)==set(sb.CHOICES)-{'稿件'}
    desk.flags['稿件'][1].invoke()
    assert desk.make['state']=='normal'
    t = monotonic()
    invoke(desk.make)
    elapsed = monotonic()-t
    s = desk.state
    assert s and s['status']=='ready' and not s['publishable'] and not s['externalCalls']
    source = Draft(ROOT,s['run'])
    assert source.shot('s01')['zh']==desk.values['zh'].get()
    assert len(source.files)==17
    assert source.options=={k:desk.draft[k] for k in source.options}
    report = dict(seconds=round(elapsed,2),draft=desk.draft,options=source.options,
                  files=source.files,state=s,model='fixture' if word!='Orbit' else 'local')
    if word=='Orbit':
        source.edit('s01','跟随金色的光点。',source.version['revision'])
        second = source.export(source.version['revision'])
        final = Draft(ROOT,second['run'])
        assert final.options==source.options and final.lock==source.lock
        kept = [k for k,v in source.files.items() if final.files[k]==v]
        assert all(k in kept for k in ['music.wav','voice.wav','mix.wav','sfx.wav','01-s01.mp4','02-s02.mp4','03-s03.mp4'])
        assert final.shot('s01')['zh']=='跟随金色的光点。'
        source.rollback(source.version['revision'])
        assert source.shot('s01')['zh']==desk.values['zh'].get()
        report.update(export=second['run'],identical=kept,rollback=True)
    invoke(desk.history_button)
    assert desk.state and desk.state['run']==s['run'] and not desk.approved
    assert desk.make['state']=='disabled' and desk.edit['state']=='normal'
    desk.listing.selection_clear(0,'end')
    desk.listing.selection_set(1)
    desk.select()
    assert desk.index==1 and desk.preview.cget('image') and len(desk.frames)==3
    report['reopen'] = True
    out = OUT/(word+'.json')
    if out.exists():
        assert report['files']==sb.wf.read(out)['files']
        out = OUT/(word+'-repeat.json')
    sb.wf.atomic(out,report)


if __name__=='__main__':
    import sys
    errors = []
    window = tk.Tk()
    window.withdraw()
    window.report_callback_exception = lambda kind,value,tb:errors.append(value)
    desk = Director(window, ROOT)
    with patch.object(sb.cloud,'saved_key',return_value=''), \
         patch.object(sb.cloud.http.client,'HTTPSConnection',side_effect=AssertionError):
        for name in sys.argv[1:] or ['Orbit',*CASES]:
            trial(name)
    desk.close()
