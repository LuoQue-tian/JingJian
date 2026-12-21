import tkinter as tk
BG='#101820';PANEL='#1b2935';INK='#e8f3ef';MUTED='#afc2cb';MINT='#a6e5cc'
def label(parent,text,fg=INK,size=11,bg=BG):
    return tk.Label(parent,text=text,bg=bg,fg=fg,anchor='w',justify='left',font=('Microsoft YaHei UI',size))
def button(p,text,action,primary=False):
    b=tk.Button(p,text=text,command=action,bg=MINT if primary else '#304356',fg=BG if primary else INK,
        activebackground='#d2f1e2',activeforeground=BG,relief='flat',cursor='hand2',padx=14,pady=7,font=('Microsoft YaHei UI',11))
    b.pack(side='left',padx=(0,10));return b
