# Changelog

## 2026-12-24 v0.1.0

- 初版程式包入庫：subscriber / ping_common / send_ping / actions-ping.yml / systemd unit / SPEC。
- actions-ping.yml 相對原始討論版的修正：
  - 新增 `issues`（opened/reopened）觸發，device-info issue 開立也能即時通知。
  - 新增 `workflow_run`（completed）觸發，CI 跑完也會按門鈴；排除 muse-ping 自身避免迴圈。
  - MQTT client_id 改為每 run 唯一，避免多 repo 同時 publish 互踢。
  - Secrets 不存在（fork PR 等）時跳過並成功結束，不亮紅燈。
