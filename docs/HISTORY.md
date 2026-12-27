# 開發沿革與修復紀錄

本文件記錄 event-doorbell 從設計、實測、事故到修復的完整沿革，供參考者避開同樣問題。

## 設計（2026-12-24）
- GitHub Actions 以 HMAC 簽名 ping 發到公共 MQTT broker，本地訂閱端驗簽入列 queue.jsonl，hook 喚醒 agent，agent 回 GitHub 核對真實狀態後才行動。ping 是門鈴，不是命令。
- 加密 issue 通道：AES-256-GCM 靜態工具頁（無 key 在頁面），回覆經 muse-outbox 分支 workflow 貼留言。
- 明確不做排程輪巡 GitHub（Sit 設計原意）；每日 23:59 稽核漏件，漏件寫檢討報告區分判斷錯誤與鏈路故障。

## 實測數字
- EMQX 公共 broker persistent session 排隊：離線 3 分鐘領得到、5 分鐘遺失，邊界 3–5 分鐘。
- retained message 在 EMQX/HiveMQ/Mosquitto 公共 broker 不回放，留言板不可用。
- HiveMQ 公共太不穩（0/5），ConnectMQ 從 VM 連不到。

## 事故與修復
| 日期 | 事件 | 根因 | 修復 |
|---|---|---|---|
| 12-24 | #4/#5 漏處理 | 「不用彈出」誤讀為不處理；seen≠executed | closed-loop 規則：解密必路由必 ack |
| 12-24/25 | #7–#10 漏接 | hook 停跑 95 分鐘，self-heal 在 hook 內 | watchdog 獨立排程被動檢查 |
| 12-25 | #11 漏收 | 連線靜默斷開，process 活著假訊號 | on_disconnect log、斷線 >90 秒自退重啟 |
| 12-25/26 | #17 延遲 13 分 | worker 執行逾時、seen-on-decrypt 無 pending 狀態 | 六項修復提案：ack-first、pending/acked、喚醒掃未 ack、被動警示、分段時間戳、worker 不做長研究 |
| 12-27 | #21/#22 延遲 | ack 漏送 + 核准卡綁指令寫法重問逾時 | canonical script 固定寫法、ack-first（見 incident-2026-12-27） |

## 恢復偵測演進（2026-12-27）
參考 Telegram long-polling POC 的恢復邏輯（heartbeat + desired_state + bootstrap）：
- 訂閱端每 10 秒寫 state/status.json（updated_at、connected、pid）。
- hook 每 5 秒檢查 queue 與 heartbeat；desired_state=enabled 且 stale >30 秒，喚醒 agent 跑 bootstrap.sh 重裝 systemd unit，120 秒冷卻防狂喚醒。
- 模擬 VM 更換實測約 59 秒恢復；真實更換 2026-12-27 五次（03:53、05:47、10:19、15:46、17:50）皆自動恢復，前三次離線 <1 分鐘。
- 與 Telegram 方案差異：Telegram update 由伺服器保管、offset 補收不遺失；MQTT 公共 broker 不保管，靠快速恢復壓進 session 邊界。

## 待辦
- pending/acked 狀態機完整套用與端到端驗證。
- outbox canonical script 消除核准重問。
- watchdog 降頻為 hook 後備（偵測 hook 停跑並繞過處理 queue）。
