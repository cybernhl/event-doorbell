# Incident 2026-12-27: approval re-ask + ack 漏送（#21/#22 延遲）

## 時間線（Asia/Taipei）
- 19:00 issue #20 開出，ping 入列、解密、加密 ack 完成。
- 19:10 issue #21 開出，ping 準時入列（19:10:24）、解密成功，但 ack 未送出。
- 19:15 Sit 等 5 分鐘無回覆，重發同一內容為 #22 並加問原因；ping 19:16:02 入列。
- 19:11 處理 worker 執行 `git fetch` 查 outbox，跳出本機指令核准卡；19:20 逾時未決。
- 19:21 換指令寫法再跳一張核准卡；19:27 Sit 按「site always allowed」放行。
- 之後 #21/#22 加密 ack 送出（outbox commit 03ac927，workflow delivered）。

## 根因（兩段，皆非 ping/訂閱端）
1. **seen ≠ acked**：#21 解密即標記 seen，ack 漏送無人察覺，與 #4/#5、#17 同類。
2. **核准卡綁指令寫法+目的地**：SSH deploy key 與 GitHub Secrets 都已就緒且通，但本機執行核准是另一層；worker 每次寫的指令稍有不同（是否帶 SSH key 參數、路徑寫法），就被當新指令重新詢問，逾時即卡住整條處理鏈。使用者感受為「權限明明給過，為何又問」。

## 修復方向
- outbox 操作固定成 canonical script（單一指令寫法），核准一次後不再重問。
- ack-first：解密後先送 received/routing ack，不等 fetch/研究。
- pending/acked 狀態機：未 ack 任務在每次喚醒掃描補送（六項修復提案，見 HISTORY）。
- heartbeat 恢復偵測（2026-12-27 上線）：訂閱端每 10 秒寫 status.json，hook 每 5 秒檢查，stale >30 秒喚醒 agent 跑 bootstrap.sh 重裝 unit，120 秒冷卻。

## 教訓
門鈴鏈每一環都要有「沒完成會被看見」的狀態：ping 入列、解密、ack、路由各自留痕；任何一環靠「應該有做」都會在 VM 更換、核准逾時、worker timeout 時靜默遺失。
