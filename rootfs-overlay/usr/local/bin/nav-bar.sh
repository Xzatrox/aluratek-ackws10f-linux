#!/bin/bash
# Minimal always-on-top nav strip using xmessage-like approach via python tkinter
python3 - <<'PY' &
import tkinter as tk, subprocess, os
os.environ.setdefault('DISPLAY',':0')
r=tk.Tk(); r.attributes('-topmost',True); r.overrideredirect(True)
r.geometry('+340+720')
def k(c): subprocess.Popen(['xdotool','key',c])
for txt,cmd in [('◀','alt+Left'),('▶','alt+Right'),('⟳','F5'),('⌂','alt+Home'),('✕',None)]:
    b=tk.Button(r,text=txt,font=('DejaVu Sans',22),width=3,
        command=(lambda c=cmd: k(c)) if cmd else r.destroy)
    b.pack(side='left')
r.after(6000,r.destroy)
r.mainloop()
PY
