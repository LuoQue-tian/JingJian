"""Exercise the actual settings button, probes and A/B viewer. No network or writes to projects."""
import tkinter as tk
from tkinter import ttk
import time
from pipeline.dialogue_app import Dialogue, studio


def descendants(root):
    for widget in root.winfo_children():
        yield widget
        yield from descendants(widget)


def until(root, condition, timeout=60):
    start = time.monotonic()
    while time.monotonic()-start < timeout:
        root.update()
        if condition():
            return
        time.sleep(.04)
    raise TimeoutError('窗口响应超时')


def run():
    root = tk.Tk()
    app = Dialogue(root)
    try:
        app.advanced()
        next(w for w in descendants(root) if 'text' in w.keys() and w['text']=='环境与依赖').invoke()
        tree = next(w for w in descendants(root) if isinstance(w,ttk.Treeview))
        until(root,tree.get_children)
        assert len(tree.get_children())>=15
        for key in tree.get_children():
            print(*tree.item(key,'values'))
        tree.selection_set('2')
        root.update()
        assert any(w['state']!='disabled' for w in descendants(root) if isinstance(w,ttk.Button) and w['text']=='复制命令')
        tree.winfo_toplevel().master.destroy()
        folder=studio.ROOT/'dc918d1fabc941358f8a36ba1e8148e6'
        if (folder/'session.json').exists():
            app.restore(folder)
            until(root, lambda:not app.busy)
            assert not app.last_error,app.last_error
            app.monitor.seek(60)
            for side in 'AB':
                app.switch(side)
                until(root,lambda:not app.busy and app.monitor.frame.get()==60 and getattr(app.monitor,'photo',None))
            print('PASS A/B frame 60')
        else:
            print('SKIP A/B sample missing')
        print('PASS settings')
    finally:
        app.close()


if __name__ == '__main__':
    run()
