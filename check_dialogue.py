"""Exercise Tk inputs, a fake HTTPS transport and an isolated Windows credential target."""
import os
from pathlib import Path
import shutil
import tempfile
import time
import tkinter as tk
import uuid
from unittest.mock import patch
from pipeline import subtitle_desk as panel
from pipeline.test_dialogue import TOKEN, envelope, cloud
from pipeline.quick_edit import ag, wf


def children(w):
    for c in w.winfo_children():
        yield c
        yield from children(c)


def click(w, caption):
    next(c for c in children(w) if isinstance(c,tk.Button) and c.cget('text')==caption).invoke()


def finish():
    limit = time.monotonic()+30
    while editor.busy:
        assert time.monotonic()<limit
        root.update()
        time.sleep(.02)
    root.update()


def send(text):
    editor.chat.input.insert(0,text)
    editor.chat.send_button.invoke()
    finish()


def test(folder):
    global root, editor
    run=wf.read(ag.ROOT/'demo.json')['run']
    for name in ('deliveries','runs'):
        shutil.copytree(ag.ROOT/name/run,folder/name/run)
    root=tk.Tk()
    root.withdraw()
    errors=[]
    root.report_callback_exception=lambda cls,exc,tb:errors.append(cls.__name__)
    editor=panel.Editor(root,folder,run)
    finish()
    editor.chat.toggle.invoke()
    assert not editor.chat.timeline.winfo_manager()
    send('跳到第一镜')
    assert editor.key=='s01' and editor.chat.timeline.winfo_manager()
    editor.cuts[1].invoke()
    finish()
    old=editor.tools.version
    send('改短点')
    assert editor.tools.version==old
    assert '请指定一个镜头' in editor.chat.log.get('1.0','end')
    with patch.object(cloud.http.client,'HTTPSConnection') as connect:
        editor.chat.config.invoke()
        root.update()
        popup=next(w for w in children(root) if isinstance(w,tk.Toplevel))
        masked=next(w for w in children(popup) if isinstance(w,tk.Entry))
        assert masked.cget('show')=='*'
        masked.insert(0,TOKEN)
        click(popup,'启用')
        connect.assert_not_called()
        assert editor.chat.secret==TOKEN
        response=connect.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=envelope()
        send('请让第二镜的字幕更口语一点')
        assert editor.tools.version==old and editor.chat.proposal.text=='月亮被云遮住了。'
        assert connect.call_count==1
        editor.chat.accept.invoke()
        finish()
        assert editor.saved=='月亮被云遮住了。'
        editor.chat.back.invoke()
        finish()
        assert editor.saved=='它遮住了月亮。'
        assert connect.call_count==1
        send('这句'+TOKEN)
        assert TOKEN not in editor.chat.log.get('1.0','end')
        assert TOKEN.encode() not in editor.draft.head.read_bytes()
        response.status=401
        send('这句再短一点')
        assert connect.call_count==2 and '密钥未通过验证' in editor.chat.log.get('1.0','end')
        assert editor.saved=='它遮住了月亮。'
        assert not errors,errors
        print('PASS Tk fold, seek, settings, masked input, no request on enable, suggestion, apply, undo, secret refusal and 401')
        print('Window size',root.winfo_reqwidth(),root.winfo_reqheight())
    editor.close()


if __name__=='__main__':
    with patch.object(cloud,'CREDENTIAL','JingJian-Test/'+uuid.uuid4().hex),patch.dict(os.environ,DEEPSEEK_API_KEY=''):
        try:
            cloud.remember(TOKEN)
            assert cloud.saved_key()==TOKEN
            print('PASS isolated Windows credential round trip')
        finally:
            cloud.forget()
        assert cloud.saved_key()==''
        with tempfile.TemporaryDirectory() as td:
            test(Path(td))
