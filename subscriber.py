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

from ping_common import verify_ping

CFG = json.load(open(os.path.join(os.path.dirname(__file__), "config.json")))
QUEUE = CFG["queue"]
os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
LOCK = threading.Lock()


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
    print(f"connected rc={reason_code}", flush=True)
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
        clean_session=False,
    )
    client.tls_set()
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=5, max_delay=120)
    # Direct-TCP approval on Muse may hold the first connection a while;
    # paho's default 5s connect timeout is too short for that.
    client._connect_timeout = 120
    client.connect_async(CFG["broker"], int(CFG["port"]), keepalive=60)
    client.loop_start()
    # Watchdog heartbeat: if this process hangs, systemd (WatchdogSec)
    # kills and restarts it. Restart=always covers crashes.
    while True:
        sd_notify("WATCHDOG=1")
        time.sleep(10)


if __name__ == "__main__":
    main()
