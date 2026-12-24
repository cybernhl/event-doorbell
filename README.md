# event-doorbell

GitHub repo 有事件（push / issue / PR / review / comment / CI 完成）時，
經 GitHub Actions 發一則帶 HMAC 簽名的 ping 到公眾 MQTT broker
（broker.emqx.io:8883, TLS），接收端長駐訂閱、驗簽名後寫入本機 queue，
再喚醒 AI 助理回 GitHub 查真實狀態後通知。

Ping 只是門鈴、不是指令：內容只有 repo 名和事件類型，
助理被叫醒後必須回 GitHub 驗證，不得只憑 ping 就 merge / comment / push。
平常只有一條閒置 MQTT 連線，沒有輪詢、不燒算力。
完整規格見 `SPEC.md`。

## 內容

- `subscriber.py` — 長駐訂閱程式（驗簽名、寫 queue）
- `ping_common.py` — ping 簽名／驗證
- `send_ping.py` — 手動發測試 ping
- `actions-ping.yml` — 放進目標 repo 的 `.github/workflows/muse-ping.yml`
- `muse-github-mqtt-ping.service` — systemd unit 範本（路徑依環境調整）
- `config.example.json` — 設定範本
- `SPEC.md` — 完整規格與驗收步驟

## 快速開始

1. 產生隨機 topic 與簽名鑰匙（不要用範本裡的佔位字串）：
   `python3 -c "import secrets; print('m/v1/'+secrets.token_hex(16)+'/e'); print(secrets.token_hex(32))"`
2. 複製 `config.example.json` 為 `config.json`，填入 topic、ping_secret、唯一 client_id 與 queue 路徑，權限設 600。**config.json 不要進 git、不要外流。**
3. 安裝相依：`pip install paho-mqtt`（建議用 venv）。
4. 啟動訂閱：`python3 subscriber.py`，或用 systemd unit 常駐。
5. 測試：另開終端跑 `python3 send_ping.py test/test push`，訂閱端應顯示 `queued ping test/test push`，queue 檔多一行。
6. GitHub 端：把 `actions-ping.yml` 放進每個目標 repo 的 `.github/workflows/muse-ping.yml`，並由 repo 擁有者在 Settings → Secrets and variables → Actions 新增 `MUSE_MQTT_TOPIC` 與 `MUSE_MQTT_PING_SECRET` 兩個 Secrets（值同 config.json；多個 repo 可共用同一組，ping 內含 repo 名可分辨）。
7. 在 repo 做一次 push 或開 issue，確認 Actions 成功、訂閱端入列（驗收步驟見 SPEC.md 第 7 節）。

## History

- 2026-12-24 v0.1.0：初版。訂閱端本機實測 pub/sub 入列成功；workflow 補上 `issues` 與 `workflow_run` 觸發、每 run 唯一 MQTT client_id、無 Secrets 時跳過不亮紅燈。
