#!/usr/bin/env python3
"""System-level edge gesture bar. Reads touchscreen evdev directly (works even
if browser hangs). Bottom-edge swipe up -> nav bar (back/fwd/reload/home).
Edge swipe left/right -> back/forward. Delivered via xdotool keys to Firefox."""
import subprocess, time, os
try:
    import evdev
    from evdev import InputDevice, ecodes
except ImportError:
    raise SystemExit("python3-evdev missing")

W, H = 1280, 800

def to_screen(mx, my):
    sx = (my / 1023.0) * W
    sy = (1.0 - (mx / 639.0)) * H
    return max(0.0, min(W - 1.0, sx)), max(0.0, min(H - 1.0, sy))

def find_touch():
    for p in evdev.list_devices():
        d = InputDevice(p)
        if 'silead' in d.name.lower() or 'gsl' in d.name.lower() or 'touch' in d.name.lower():
            return d
    return None

def key(combo):
    subprocess.Popen(['xdotool','key',combo], env={**os.environ,'DISPLAY':':0'})

def main():
    dev=None
    while dev is None:
        dev=find_touch()
        if dev is None: time.sleep(2)
    print(f"edge-nav: using {dev.name} ({dev.path})", flush=True)
    mx=my=None; sx=sy=None; start=None; fingers=0; t0=0
    for ev in dev.read_loop():
        if ev.type==ecodes.EV_ABS:
            if ev.code==ecodes.ABS_MT_POSITION_X:
                mx=ev.value
            elif ev.code==ecodes.ABS_MT_POSITION_Y:
                my=ev.value
            elif ev.code==ecodes.ABS_MT_TRACKING_ID:
                if ev.value>=0:
                    fingers+=1
                    if fingers==1:
                        start=None
                        t0=time.time()
                else:
                    fingers=max(0,fingers-1)
                    if fingers==0 and start and sx is not None and sy is not None:
                        dx=sx-start[0]; dy=sy-start[1]
                        dt=time.time()-t0
                        if start[1]>H-60 and dy<-80 and dt<1.0:
                            key('super')
                            subprocess.Popen(['/usr/local/bin/nav-bar.sh'],env={**os.environ,'DISPLAY':':0'})
                        elif abs(dx)>180 and abs(dy)<90 and dt<0.8:
                            key('alt+Right' if dx>0 else 'alt+Left')
                        start=None
        elif ev.type==ecodes.EV_SYN and ev.code==ecodes.SYN_REPORT:
            if mx is not None and my is not None:
                sx, sy = to_screen(mx, my)
                if fingers==1 and start is None:
                    start=(sx, sy)

if __name__=='__main__':
    main()