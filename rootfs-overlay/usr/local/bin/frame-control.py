#!/usr/bin/env python3
"""Frame control REST endpoint on :8080 (HA rest_command compatible).
GET /?cmd=back|forward|reload|home|restart|brightness&val=N"""
import http.server, subprocess, os, glob
ENV={**os.environ,'DISPLAY':':0'}
def key(c): subprocess.Popen(['xdotool','key',c],env=ENV)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        from urllib.parse import urlparse,parse_qs
        q=parse_qs(urlparse(self.path).query)
        cmd=q.get('cmd',[''])[0]; val=q.get('val',[''])[0]
        ok=True
        if cmd=='back': key('alt+Left')
        elif cmd=='forward': key('alt+Right')
        elif cmd=='reload': key('F5')
        elif cmd=='home': key('alt+Home')
        elif cmd=='restart': subprocess.Popen(['systemctl','restart','kiosk'])
        elif cmd=='reboot': subprocess.Popen(['systemctl','reboot'])
        elif cmd=='brightness':
            bl=glob.glob('/sys/class/backlight/*/brightness')
            if bl and val.isdigit(): open(bl[0],'w').write(val)
        elif cmd=='status': pass
        else: ok=False
        self.send_response(200 if ok else 400)
        self.send_header('Content-Type','application/json'); self.end_headers()
        self.wfile.write(b'{"result":"ok"}' if ok else b'{"result":"unknown cmd"}')
    def log_message(self,*a): pass
http.server.HTTPServer(('0.0.0.0',8080),H).serve_forever()
