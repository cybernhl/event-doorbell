#!/usr/bin/env python3
"""Send one test ping. Usage: send_ping.py [repo] [event]
In production the same publish happens from GitHub Actions with the
topic/secret in repo secrets (see actions-ping.yml in the design pack).
"""
import json
import os
import sys

import paho.mqtt.client as mqtt

from ping_common import make_ping

CFG = json.load(open(os.path.join(os.path.dirname(__file__), "config.json")))
repo = sys.argv[1] if len(sys.argv) > 1 else "test/test"
event = sys.argv[2] if len(sys.argv) > 2 else "push"

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                     client_id="muse-ping-sender")
client.tls_set()
client.connect(CFG["broker"], int(CFG["port"]), keepalive=30)
client.loop_start()
info = client.publish(CFG["topic"],
                      make_ping(CFG["ping_secret"], repo, event), qos=1)
info.wait_for_publish(15)
print("ping sent")
client.loop_stop()
