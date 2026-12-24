"""Ping format for public MQTT broker (content is public anyway).

Wire: {"v":1,"ts":<unix>,"repo":"owner/name","event":"push","sig":"<hmac hex>"}
sig = HMAC-SHA256(ping_secret, f"{ts}.{repo}.{event}")
The signature only filters fake pings from strangers who find the topic;
the real state is always verified on GitHub after waking.
"""
import hashlib
import hmac
import json
import time


def make_ping(secret: str, repo: str, event: str) -> str:
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{repo}.{event}".encode(),
                   hashlib.sha256).hexdigest()
    return json.dumps({"v": 1, "ts": ts, "repo": repo, "event": event,
                       "sig": sig}, separators=(",", ":"))


def verify_ping(secret: str, wire: str) -> dict:
    p = json.loads(wire)
    if p.get("v") != 1:
        raise ValueError("bad version")
    expected = hmac.new(
        secret.encode(),
        f"{p['ts']}.{p['repo']}.{p['event']}".encode(),
        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, p.get("sig", "")):
        raise ValueError("bad signature")
    if abs(int(time.time()) - int(p["ts"])) > 7 * 86400:
        raise ValueError("stale ping")
    return p
