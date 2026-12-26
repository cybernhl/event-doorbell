#!/usr/bin/env bash
# Reinstall the subscriber after VM replacement (unit/venv wiped, home kept).
set -euo pipefail
cd "$(dirname "$0")"
echo enabled > state/desired_state
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv && .venv/bin/pip install -q paho-mqtt cryptography
fi
cp muse-github-mqtt-ping.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable muse-github-mqtt-ping.service >/dev/null 2>&1 || true
systemctl restart muse-github-mqtt-ping.service
for i in $(seq 1 30); do
  if systemctl is-active --quiet muse-github-mqtt-ping.service; then
    age=$(( $(date +%s) - $(python3 -c "import json;print(json.load(open('state/status.json'))['updated_at'])" 2>/dev/null || echo 0) ))
    if [[ $age -lt 30 ]]; then echo "recovered: active, heartbeat age ${age}s"; exit 0; fi
  fi
  sleep 2
done
echo "recovery not confirmed within 60s" >&2; exit 1
