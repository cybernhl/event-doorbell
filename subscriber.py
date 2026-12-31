#!/usr/bin/env python3
"""Long-running subscriber: public broker ping -> local queue file.
A Muse hook polls the queue file and wakes an agent on growth.
Run under systemd (see DESIGN.md) with the venv python:
  ~/workspace/github-mqtt-ping/.venv/bin/python subscriber.py
"""
import json
import os
import socket
import threading
import time

import paho.mqtt.client as mqtt
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties

from ping_common import verify_ping

CFG = json.load(open(os.path.join(os.path.dirname(__file__), "config.json")))
QUEUE = CFG["queue"]
STATUS = os.path.join(os.path.dirname(QUEUE), "status.json")
os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
LOCK = threading.Lock()


def write_heartbeat(connected):
    """Local heartbeat file the hook watches (stale >30s = listener dead)."""
    try:
        tmp = STATUS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"updated_at": int(time.time()),
                       "connected": bool(connected),
                       "pid": os.getpid()}, f)
        os.replace(tmp, STATUS)
    except OSError:
        pass


def sd_notify(state):
    """systemd watchdog heartbeat; no-op outside systemd."""
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.connect(addr)
            s.sendall(state.encode())
    except OSError:
        pass


def on_connect(client, userdata, flags, reason_code, properties=None):
    granted = getattr(properties, "SessionExpiryInterval", None) if properties else None
    print(f"connected rc={reason_code} session_present={flags.session_present} "
          f"granted_session_expiry={granted}", flush=True)
    client.subscribe(CFG["topic"], qos=1)
    sd_notify("READY=1")


def on_disconnect(client, userdata, flags, reason_code, properties=None):
    print(f"disconnected rc={reason_code}", flush=True)


def on_message(client, userdata, msg):
    try:
        ping = verify_ping(CFG["ping_secret"], msg.payload.decode())
    except Exception as e:
        print(f"dropped invalid ping: {e}", flush=True)
        return
    with LOCK, open(QUEUE, "a", encoding="utf-8") as f:
        f.write(json.dumps(ping, ensure_ascii=False) + "\n")
    print(f"queued ping {ping['repo']} {ping['event']}", flush=True)


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=CFG["client_id"],
        protocol=mqtt.MQTTv5,
    )
    client.tls_set()
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    # EMQX free public broker default session expiry is ~5 minutes, shorter
    # than a typical VM-replacement offline window (~12 min median), so
    # queued QoS1 pings died with the session. MQTT 5 lets the client
    # request a longer Session Expiry Interval; measured 2026-12-31 on
    # broker.emqx.io: requesting 3600s, a QoS1 message published after
    # 390s offline was delivered on reconnect (session_present=true, no
    # CONNACK shortening declared). Request 1 hour so routine offline
    # windows queue instead of losing the ping. Retry delays stay short.
    client.reconnect_delay_set(min_delay=2, max_delay=15)
    # Direct-TCP approval on Muse may hold the first connection a while;
    # paho's default 5s connect timeout is too short for that.
    client._connect_timeout = 120
    connect_props = Properties(PacketTypes.CONNECT)
    connect_props.SessionExpiryInterval = 3600
    client.connect_async(CFG["broker"], int(CFG["port"]), keepalive=30,
                         clean_start=False, properties=connect_props)
    client.loop_start()
    # Watchdog heartbeat: if this process hangs, systemd (WatchdogSec)
    # kills and restarts it. Restart=always covers crashes.
    # If paho stays disconnected >90s despite auto-reconnect, exit and let
    # systemd start a fresh process instead of sitting in a dead loop.
    started = time.time()
    disconnected_since = None
    while True:
        sd_notify("WATCHDOG=1")
        write_heartbeat(client.is_connected())
        if client.is_connected():
            disconnected_since = None
        elif time.time() - started < 150:
            pass  # first connect may be held by TCP approval; grace period
        elif disconnected_since is None:
            disconnected_since = time.time()
        elif time.time() - disconnected_since > 90:
            print("disconnected >90s, exiting for systemd restart", flush=True)
            raise SystemExit(1)
        time.sleep(10)


if __name__ == "__main__":
    main()
