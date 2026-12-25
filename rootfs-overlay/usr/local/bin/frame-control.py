#!/usr/bin/env python3
"""Frame control REST endpoint on :8080 (HA rest_command / sensor compatible).
GET /?cmd=back|forward|reload|home|restart|reboot|status|accel|brightness&val=N|rotate&val=DIR"""
import glob
import http.server
import json
import os
import subprocess
from urllib.parse import parse_qs, urlparse

ENV = {**os.environ, "DISPLAY": ":0"}

ROTATE_MATRICES = {
    "left": ["0", "1", "0", "-1", "0", "1", "0", "0", "1"],
    "right": ["0", "-1", "1", "1", "0", "0", "0", "0", "1"],
    "normal": ["1", "0", "0", "0", "1", "0", "0", "0", "1"],
    "inverted": ["-1", "0", "1", "0", "-1", "1", "0", "0", "1"],
}


def key(c):
    subprocess.Popen(["xdotool", "key", c], env=ENV)


def read_accel():
    for dev in sorted(glob.glob("/sys/bus/iio/devices/iio:device*")):
        name_p = os.path.join(dev, "name")
        if not os.path.exists(name_p):
            continue
        if open(name_p).read().strip() != "da280":
            continue
        scale = float(open(os.path.join(dev, "in_accel_scale")).read().strip())
        rx = int(open(os.path.join(dev, "in_accel_x_raw")).read().strip())
        ry = int(open(os.path.join(dev, "in_accel_y_raw")).read().strip())
        rz = int(open(os.path.join(dev, "in_accel_z_raw")).read().strip())
        gx, gy, gz = round(rx / 4096.0, 3), round(ry / 4096.0, 3), round(rz / 4096.0, 3)
        ax, ay, az = abs(rx), abs(ry), abs(rz)
        if az > 2800 and az > ax and az > ay:
            orient = "flat-up" if rz > 0 else "flat-down"
        elif ay >= ax:
            orient = "landscape" if ry > 0 else "landscape-inverted"
        else:
            orient = "portrait-right" if rx > 0 else "portrait-left"
        return {
            "device": "da280",
            "raw": {"x": rx, "y": ry, "z": rz},
            "g": {"x": gx, "y": gy, "z": gz},
            "ms2": {
                "x": round(rx * scale, 3),
                "y": round(ry * scale, 3),
                "z": round(rz * scale, 3),
            },
            "orientation": orient,
        }
    return None


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = parse_qs(urlparse(self.path).query)
        cmd = q.get("cmd", [""])[0]
        val = q.get("val", [""])[0]
        ok = True
        body = {"result": "ok"}

        if cmd == "back":
            key("alt+Left")
        elif cmd == "forward":
            key("alt+Right")
        elif cmd == "reload":
            key("F5")
        elif cmd == "home":
            key("alt+Home")
        elif cmd == "restart":
            subprocess.Popen(["systemctl", "restart", "kiosk"])
        elif cmd == "reboot":
            subprocess.Popen(["systemctl", "reboot"])
        elif cmd == "brightness":
            bl = glob.glob("/sys/class/backlight/*/brightness")
            if bl and val.isdigit():
                open(bl[0], "w").write(val)
            else:
                ok = False
        elif cmd == "rotate":
            if val in ROTATE_MATRICES:
                subprocess.run(["xrandr", "--output", "DSI-1", "--rotate", val], env=ENV)
                subprocess.run(
                    ["xinput", "set-prop", "silead_ts", "Coordinate Transformation Matrix"]
                    + ROTATE_MATRICES[val],
                    env=ENV,
                )
            else:
                ok = False
        elif cmd == "accel":
            acc = read_accel()
            if acc is None:
                ok = False
                body = {"result": "no accel"}
            else:
                body = {"result": "ok", **acc}
        elif cmd == "status":
            acc = read_accel()
            if acc:
                body["orientation"] = acc["orientation"]
        else:
            ok = False

        if not ok and body == {"result": "ok"}:
            body = {"result": "unknown or invalid cmd"}

        payload = json.dumps(body).encode("utf-8")
        self.send_response(200 if ok else 400)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *a):
        pass


http.server.HTTPServer(("0.0.0.0", 8080), H).serve_forever()
