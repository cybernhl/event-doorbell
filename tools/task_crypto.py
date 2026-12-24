#!/usr/bin/env python3
"""Encrypted issue task envelope (AES-256-GCM), Muse side.

Wire format pasted into a GitHub issue body:
  -----BEGIN MUSE TASK-----
  <base64(nonce12 || ciphertext+tag), wrapped at 64 chars>
  -----END MUSE TASK-----
Plaintext is JSON: {v, id, ts, exp, kind, body}
kind: task | reply | auth-request | auth-response
Key: base64 32-byte key in ~/.config/event-doorbell/task-key.b64 (mode 600).
The same key is pasted by Sit into the static encrypt page (client-side only).
"""
import base64
import json
import os
import secrets
import sys
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

AAD = b"muse-task-v1"
KEY_PATH = os.path.expanduser("~/.config/event-doorbell/task-key.b64")
SEEN_PATH = os.path.expanduser("~/.config/event-doorbell/seen-task-ids.json")


def load_key() -> bytes:
    return base64.b64decode(open(KEY_PATH).read().strip())


def encrypt(kind: str, body: str, ttl_secs: int = 7 * 86400) -> str:
    now = int(time.time())
    plain = json.dumps(
        {"v": 1, "id": secrets.token_hex(8), "ts": now,
         "exp": now + ttl_secs, "kind": kind, "body": body},
        ensure_ascii=False, separators=(",", ":")).encode()
    nonce = secrets.token_bytes(12)
    ct = AESGCM(load_key()).encrypt(nonce, plain, AAD)
    b64 = base64.b64encode(nonce + ct).decode()
    lines = [b64[i:i + 64] for i in range(0, len(b64), 64)]
    return "-----BEGIN MUSE TASK-----\n" + "\n".join(lines) + \
        "\n-----END MUSE TASK-----"


def decrypt(wire: str, check_replay: bool = True) -> dict:
    start = wire.index("-----BEGIN MUSE TASK-----")
    end = wire.index("-----END MUSE TASK-----")
    b64 = "".join(wire[start:end].splitlines()[1:])
    raw = base64.b64decode(b64)
    plain = AESGCM(load_key()).decrypt(raw[:12], raw[12:], AAD)
    task = json.loads(plain)
    if task.get("v") != 1:
        raise ValueError("bad version")
    if int(time.time()) > int(task["exp"]):
        raise ValueError("expired task")
    if check_replay:
        seen = []
        if os.path.exists(SEEN_PATH):
            seen = json.load(open(SEEN_PATH))
        if task["id"] in seen:
            raise ValueError(f"replay: task id {task['id']} already seen")
        seen.append(task["id"])
        with open(SEEN_PATH, "w") as f:
            json.dump(seen[-1000:], f)
        os.chmod(SEEN_PATH, 0o600)
    return task


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "encrypt":
        print(encrypt(sys.argv[2], sys.stdin.read()))
    elif len(sys.argv) >= 2 and sys.argv[1] == "decrypt":
        print(json.dumps(decrypt(sys.stdin.read()), ensure_ascii=False, indent=2))
    else:
        sys.exit("usage: task_crypto.py encrypt <kind> | decrypt  (stdin)")
