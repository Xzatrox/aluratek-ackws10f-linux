#!/usr/bin/env python3
"""Home Assistant MQTT Discovery agent for Aluratek ACKWS10F / AWFC10F."""
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

import paho.mqtt.client as mqtt

BROKER = os.environ.get("MQTT_HOST", "homeassistant.local")
PORT = int(os.environ.get("MQTT_PORT", "1883"))
USER = os.environ.get("MQTT_USER", "")
PASSWORD = os.environ.get("MQTT_PASS", "")
TLS = os.environ.get("MQTT_TLS", "0") == "1"
POLL_SEC = int(os.environ.get("MQTT_POLL_SEC", "15"))
DISCOVERY_PREFIX = os.environ.get("HA_DISCOVERY_PREFIX", "homeassistant")
DISPLAY_ENV = {**os.environ, "DISPLAY": ":0"}

BL_DIR = "/sys/class/backlight/backlight"
ROTATE_MATRICES = {
    "left": ["0", "1", "0", "-1", "0", "1", "0", "0", "1"],
    "right": ["0", "-1", "1", "1", "0", "0", "0", "0", "1"],
    "normal": ["1", "0", "0", "0", "1", "0", "0", "0", "1"],
    "inverted": ["-1", "0", "1", "0", "-1", "1", "0", "0", "1"],
}

running = True
last_nonzero_brightness = 8


def handle_sig(_signum, _frame):
    global running
    running = False


signal.signal(signal.SIGTERM, handle_sig)
signal.signal(signal.SIGINT, handle_sig)


def read_mac(iface="wlan0"):
    try:
        return open(f"/sys/class/net/{iface}/address").read().strip().lower()
    except OSError:
        return "00:00:00:00:00:00"


def get_ip(iface="wlan0"):
    try:
        out = subprocess.check_output(["ip", "-4", "-o", "addr", "show", iface], text=True, timeout=2)
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
        return m.group(1) if m else ""
    except Exception:
        return ""


def get_wifi_rssi(iface="wlan0"):
    try:
        out = subprocess.check_output(["/sbin/iw", "dev", iface, "link"], text=True, timeout=2)
        m = re.search(r"signal:\s*(-?\d+)\s*dBm", out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def get_mem_avail_mib():
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    return None


def get_disk_free_mib():
    try:
        u = shutil.disk_usage("/")
        return round(u.free / (1024.0 * 1024.0), 1)
    except Exception:
        return None


def get_load_1m():
    try:
        return round(os.getloadavg()[0], 2)
    except Exception:
        return None


def get_uptime_sec():
    try:
        return int(float(open("/proc/uptime").read().split()[0]))
    except Exception:
        return None


def get_bl_max():
    try:
        return int(open(f"{BL_DIR}/max_brightness").read().strip())
    except Exception:
        return 10


def get_bl_brightness():
    try:
        return int(open(f"{BL_DIR}/brightness").read().strip())
    except Exception:
        return 0


def set_bl_brightness(val):
    global last_nonzero_brightness
    mx = get_bl_max()
    v = max(0, min(mx, int(val)))
    if v > 0:
        last_nonzero_brightness = v
    with open(f"{BL_DIR}/brightness", "w") as f:
        f.write(str(v))
    return v


def get_rotation():
    try:
        out = subprocess.check_output(["xrandr", "--query"], env=DISPLAY_ENV, text=True, timeout=2)
        m = re.search(r"DSI-1 connected primary \d+x\d+\+\d+\+\d+ (left|right|inverted|normal)", out)
        if m:
            return m.group(1)
        m2 = re.search(r"DSI-1 connected [^\n]* (left|right|inverted) \(", out)
        return m2.group(1) if m2 else "normal"
    except Exception:
        return "left"


def set_rotation(rot):
    if rot not in ROTATE_MATRICES:
        return False
    subprocess.run(["xrandr", "--output", "DSI-1", "--rotate", rot], env=DISPLAY_ENV, timeout=3)
    subprocess.run(
        ["xinput", "set-prop", "silead_ts", "Coordinate Transformation Matrix"]
        + ROTATE_MATRICES[rot],
        env=DISPLAY_ENV,
        timeout=3,
    )
    return True


def read_accel():
    for dev in sorted(glob.glob("/sys/bus/iio/devices/iio:device*")):
        name_p = os.path.join(dev, "name")
        if not os.path.exists(name_p) or open(name_p).read().strip() != "da280":
            continue
        try:
            scale = float(open(os.path.join(dev, "in_accel_scale")).read().strip())
            rx = int(open(os.path.join(dev, "in_accel_x_raw")).read().strip())
            ry = int(open(os.path.join(dev, "in_accel_y_raw")).read().strip())
            rz = int(open(os.path.join(dev, "in_accel_z_raw")).read().strip())
            ax, ay, az = abs(rx), abs(ry), abs(rz)
            if az > 2800 and az > ax and az > ay:
                orient = "flat-up" if rz > 0 else "flat-down"
            elif ay >= ax:
                orient = "landscape" if ry > 0 else "landscape-inverted"
            else:
                orient = "portrait-right" if rx > 0 else "portrait-left"
            return orient, {
                "raw_x": rx,
                "raw_y": ry,
                "raw_z": rz,
                "g_x": round(rx / 4096.0, 3),
                "g_y": round(ry / 4096.0, 3),
                "g_z": round(rz / 4096.0, 3),
                "ms2_x": round(rx * scale, 3),
                "ms2_y": round(ry * scale, 3),
                "ms2_z": round(rz * scale, 3),
            }
        except Exception:
            pass
    return None, None


MAC = read_mac("wlan0")
NODE_SHORT = MAC.replace(":", "") or "ackws10f"
NODE_ID = f"aluratek_ackws10f_{NODE_SHORT}"
BASE = f"aluratek_frame/{NODE_SHORT}"
AVAIL_TOPIC = f"{BASE}/status"
BL_MAX = get_bl_max()


def device_info():
    ip = get_ip("wlan0")
    info = {
        "identifiers": [NODE_ID],
        "name": "Aluratek Frame",
        "manufacturer": "Aluratek",
        "model": "ACKWS10F / AWFC10F (Allwinner A33)",
        "sw_version": "Linux 6.12 / Debian 12",
        "connections": [["mac", MAC]],
    }
    if ip:
        info["configuration_url"] = f"http://{ip}:8080"
    return info


def publish_discovery(client):
    dev = device_info()

    def pub_cfg(comp, obj_id, payload):
        payload["unique_id"] = f"{NODE_ID}_{obj_id}"
        payload["device"] = dev
        payload["availability_topic"] = AVAIL_TOPIC
        topic = f"{DISCOVERY_PREFIX}/{comp}/{NODE_ID}/{obj_id}/config"
        client.publish(topic, json.dumps(payload), qos=1, retain=True)

    # Backlight light
    pub_cfg("light", "backlight", {
        "name": "Screen Backlight",
        "state_topic": f"{BASE}/backlight/state",
        "command_topic": f"{BASE}/backlight/set",
        "brightness_state_topic": f"{BASE}/backlight/brightness",
        "brightness_command_topic": f"{BASE}/backlight/brightness/set",
        "brightness_scale": BL_MAX,
        "icon": "mdi:television-ambient-light",
    })

    # Display rotation select
    pub_cfg("select", "rotation", {
        "name": "Display Rotation",
        "options": ["left", "right", "normal", "inverted"],
        "state_topic": f"{BASE}/rotation/state",
        "command_topic": f"{BASE}/rotation/set",
        "entity_category": "config",
        "icon": "mdi:screen-rotation",
    })

    # Control buttons
    buttons = [
        ("reload", "Reload Dashboard", "mdi:refresh", None),
        ("home", "Home Dashboard", "mdi:home", None),
        ("back", "Browser Back", "mdi:arrow-left", None),
        ("restart_kiosk", "Restart Kiosk", "mdi:application-cog", "config"),
        ("reboot", "Reboot Frame", "mdi:restart", "config"),
    ]
    for bid, name, icon, cat in buttons:
        p = {
            "name": name,
            "command_topic": f"{BASE}/button/{bid}/press",
            "payload_press": "PRESS",
            "icon": icon,
        }
        if bid == "reboot":
            p["device_class"] = "restart"
        if cat:
            p["entity_category"] = cat
        pub_cfg("button", bid, p)

    # Sensors
    sensors = [
        ("wifi_rssi", "Wi-Fi Signal", "signal_strength", "dBm", "measurement", "diagnostic", "mdi:wifi"),
        ("mem_available", "Memory Available", "data_size", "MiB", "measurement", "diagnostic", "mdi:memory"),
        ("disk_free", "SD Free Space", "data_size", "MiB", "measurement", "diagnostic", "mdi:micro-sd"),
        ("cpu_load", "CPU Load (1m)", None, None, "measurement", "diagnostic", "mdi:gauge"),
        ("uptime", "Uptime", "duration", "s", "total_increasing", "diagnostic", "mdi:timer-outline"),
        ("ip_address", "IP Address", None, None, None, "diagnostic", "mdi:ip-network"),
    ]
    for sid, name, dclass, unit, sclass, cat, icon in sensors:
        p = {
            "name": name,
            "state_topic": f"{BASE}/sensor/{sid}",
            "icon": icon,
        }
        if dclass:
            p["device_class"] = dclass
        if unit:
            p["unit_of_measurement"] = unit
        if sclass:
            p["state_class"] = sclass
        if cat:
            p["entity_category"] = cat
        pub_cfg("sensor", sid, p)

    # Accelerometer orientation sensor (only if present)
    orient, _ = read_accel()
    if orient is not None:
        pub_cfg("sensor", "orientation", {
            "name": "Orientation",
            "state_topic": f"{BASE}/sensor/orientation",
            "json_attributes_topic": f"{BASE}/sensor/orientation_attrs",
            "icon": "mdi:axis-arrow",
        })


def publish_backlight(client):
    b = get_bl_brightness()
    client.publish(f"{BASE}/backlight/state", "ON" if b > 0 else "OFF", qos=0, retain=True)
    client.publish(f"{BASE}/backlight/brightness", str(b), qos=0, retain=True)
    return b


def publish_rotation(client):
    r = get_rotation()
    client.publish(f"{BASE}/rotation/state", r, qos=0, retain=True)
    return r


def publish_telemetry(client):
    publish_backlight(client)
    publish_rotation(client)

    vals = {
        "wifi_rssi": get_wifi_rssi("wlan0"),
        "mem_available": get_mem_avail_mib(),
        "disk_free": get_disk_free_mib(),
        "cpu_load": get_load_1m(),
        "uptime": get_uptime_sec(),
        "ip_address": get_ip("wlan0"),
    }
    for k, v in vals.items():
        if v is not None and v != "":
            client.publish(f"{BASE}/sensor/{k}", str(v), qos=0, retain=True)

    orient, attrs = read_accel()
    if orient is not None:
        client.publish(f"{BASE}/sensor/orientation", orient, qos=0, retain=True)
        client.publish(f"{BASE}/sensor/orientation_attrs", json.dumps(attrs), qos=0, retain=True)


def on_connect(client, _userdata, _flags, rc):
    if rc != 0:
        print(f"MQTT connect failed rc={rc}", flush=True)
        return
    print(f"MQTT connected to {BROKER}:{PORT} as {NODE_ID}", flush=True)
    client.subscribe([
        (f"{BASE}/backlight/set", 1),
        (f"{BASE}/backlight/brightness/set", 1),
        (f"{BASE}/rotation/set", 1),
        (f"{BASE}/button/+/press", 1),
        (f"{DISCOVERY_PREFIX}/status", 0),
    ])
    client.publish(AVAIL_TOPIC, "online", qos=1, retain=True)
    publish_discovery(client)
    publish_telemetry(client)


def on_message(client, _userdata, msg):
    topic = msg.topic
    payload = msg.payload.decode("utf-8", errors="ignore").strip()
    try:
        if topic == f"{DISCOVERY_PREFIX}/status":
            if payload == "online":
                publish_discovery(client)
                publish_telemetry(client)
        elif topic == f"{BASE}/backlight/set":
            if payload.upper() == "OFF":
                cur = get_bl_brightness()
                if cur > 0:
                    global last_nonzero_brightness
                    last_nonzero_brightness = cur
                set_bl_brightness(0)
            elif payload.upper() == "ON":
                if get_bl_brightness() == 0:
                    set_bl_brightness(last_nonzero_brightness or 8)
            publish_backlight(client)
        elif topic == f"{BASE}/backlight/brightness/set":
            if payload.isdigit():
                set_bl_brightness(int(payload))
                publish_backlight(client)
        elif topic == f"{BASE}/rotation/set":
            if set_rotation(payload):
                publish_rotation(client)
        elif topic == f"{BASE}/button/reload/press":
            subprocess.Popen(["xdotool", "key", "F5"], env=DISPLAY_ENV)
        elif topic == f"{BASE}/button/home/press":
            subprocess.Popen(["xdotool", "key", "alt+Home"], env=DISPLAY_ENV)
        elif topic == f"{BASE}/button/back/press":
            subprocess.Popen(["xdotool", "key", "alt+Left"], env=DISPLAY_ENV)
        elif topic == f"{BASE}/button/restart_kiosk/press":
            subprocess.Popen(["systemctl", "restart", "kiosk"])
        elif topic == f"{BASE}/button/reboot/press":
            client.publish(AVAIL_TOPIC, "offline", qos=1, retain=True)
            subprocess.Popen(["systemctl", "reboot"])
    except Exception as e:
        print(f"Error handling {topic}={payload}: {e}", flush=True)


def main():
    global last_nonzero_brightness
    cur_b = get_bl_brightness()
    if cur_b > 0:
        last_nonzero_brightness = cur_b

    client = mqtt.Client(client_id=NODE_ID)
    if USER:
        client.username_pw_set(USER, PASSWORD)
    if TLS:
        client.tls_set()
    client.will_set(AVAIL_TOPIC, "offline", qos=1, retain=True)
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=2, max_delay=30)

    while running:
        try:
            client.connect(BROKER, PORT, keepalive=60)
            break
        except Exception as e:
            print(f"MQTT initial connect retry in 5s: {e}", flush=True)
            time.sleep(5)

    client.loop_start()
    last_poll = 0.0
    last_b = get_bl_brightness()
    try:
        while running:
            now = time.time()
            cur_b = get_bl_brightness()
            if cur_b != last_b:
                last_b = publish_backlight(client)
            if now - last_poll >= POLL_SEC:
                publish_telemetry(client)
                last_poll = now
            time.sleep(1)
    finally:
        try:
            client.publish(AVAIL_TOPIC, "offline", qos=1, retain=True)
            time.sleep(0.2)
            client.disconnect()
        except Exception:
            pass
        client.loop_stop()


if __name__ == "__main__":
    main()
