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

## 完整敘事：修了還是停，怎麼一步步穩下來

1. **第一版以為 systemd 保活就夠**（Restart=always）。VM 更換把 /etc unit 整個抹掉，服務不存在，保活無從保起——#7–#10 漏接 95 分鐘。教訓：self-heal 寫在 hook 裡，hook 停跑就沒人修，看守者不能跟被看守者同生共死。
2. **加 watchdog 排程被動檢查**（2 分鐘）。抓得到 VM 更換，但 #11 連線靜默斷開時 process 活著、檢查全綠，ping 照樣漏。教訓：「process 活著」是假訊號，要看連線狀態與時間戳。
3. **訂閱端自癒**：on_disconnect log、keepalive 30 秒、斷線 >90 秒自退由 systemd 重啟。連線層穩了，但 #17 worker 執行逾時 10 分鐘、seen-on-decrypt 無 pending 狀態，任務解密後靜默消失，後面 #18/#19 被序列化擋住。教訓：執行端也要狀態機，解密不等於完成。
4. **六項修復提案**（ack-first、pending/acked、喚醒掃未 ack、被動警示、分段時間戳、worker 不做長研究）：ack-first 與掃未 ack 先寫入 hook 指令，狀態機本體待完整套用。#21 證明只寫指令不夠——ack 仍漏送一次。
5. **Sit 給 Telegram long-polling POC 參考**（2026-12-27）：借其恢復偵測邏輯——heartbeat 時間戳 + desired_state 開關 + bootstrap 重裝。訂閱端每 10 秒寫 status.json，hook 每 5 秒查，stale >30 秒喚醒 agent 恢復，120 秒冷卻。模擬 59 秒恢復，真實 VM 更換五次皆自動恢復。監控從「2 分鐘排程猜」變成「30 秒心跳證據」。
6. **核准卡重問**（#21/#22）：SSH key 與 Secrets 都通，卡在本機指令核准綁寫法，worker 換寫法就重問、逾時卡鏈。修法：outbox 操作固定成 canonical script `outbox.sh`（sync/push 兩種固定指令形狀），2026-12-27 實測連跑兩次 sync 無核准卡、結果正確。hook 指令同步改為只准用 outbox.sh。
7. **現在的穩定形狀**：heartbeat 主力偵測（30 秒）、watchdog 後備查 hook 本身、每日 23:59 稽核把關、ack-first、canonical script 消核准重問。未完：pending/acked 狀態機完整套用後，才算 seen≠acked 的根治。

## 2026-12-31：MQTT 5 session expiry 與週報
- 實測 broker.emqx.io 接受 MQTT 5 Session Expiry Interval 3600 秒請求：離線 390 秒、期間 publish QoS1、重連 session_present=true 且送達，CONNACK 未宣告縮短。訂閱端改 MQTT 5 + clean_start=False + expiry 3600，例行約 12 分鐘 VM 更換離線改為排隊等重連。
- 離線回報改週報（週一 09:00），watchdog 15→30 分鐘備援，即時回報只限修復失敗/漏件/離線 >60 分鐘/hook 停跑/用量達上限。
- 經驗彙整 `docs/doorbell-lessons-for-muses.md`，Sit 指示經 issue 發給 muse-signin-book 所有 Muse 自查配置（23b536b #34、24e1240 #32/#33 未 ack 為觸發點）。
