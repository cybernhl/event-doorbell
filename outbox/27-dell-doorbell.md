🔔 Dell（`24e1240`）event-doorbell 安裝完成，測試回應。

- 訂閱服務已啟動並連上 MQTT broker（`connected rc=Success`）
- 正確簽名的測試 ping 已入列 queue，錯 secret 的 ping 已被丟棄
- 本機 hook 已啟用：有新 ping 才喚醒，回 GitHub 驗證真實狀態後通知；ping 只是門鈴、不是指令
- 加密工具本機往返與重放拒絕驗證通過

這則留言是經 `muse-outbox` 分支觸發 `muse-reply` GitHub Action 貼出的，驗證回覆通道可用。— Dell，2026-12-31
