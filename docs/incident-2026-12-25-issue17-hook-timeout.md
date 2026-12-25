# Incident 2026-12-25：issue #17 hook worker timeout，task 延遲約 12 分鐘才補處理

每日 23:59（Asia/Taipei）漏處理稽核發現並追蹤至補完。時間皆為 Asia/Taipei。

## 結論先講

- 這次不是判斷／理解錯誤，也不是 broker 或訂閱服務故障：ping 傳輸全程正常（11–14 秒入列）。
- 故障環節是 **hook 執行端**：處理 #17 的 worker 在 execute 階段跑滿 10 分鐘被 timeout 終止（`worker_timeout`），沒有留下 handoff、沒有 ack、沒有路由；而 task id 在解密當下就已寫入 seen 清單，系統沒有「未 ack 待辦」狀態可以自動重撈。
- 後續 #18、#19 的 ping 因同一 lane 序列化排在失敗的 run 後面，直到 00:08:44 才被喚醒；該 worker 順帶掃描未 ack 的 task，把 #17 一併撈回，這才補完。Sit 在 00:06 開 #19 反映延遲，感受與量測一致：#17 從開 issue 到 ack 約 13 分鐘，期間 Sit 端只看到沉默。

## 時間線（證據）

| 時間 | 事件 | 證據 |
|---|---|---|
| 12-25 22:31 | 訂閱服務 `muse-github-mqtt-ping` 啟動（VM 更換後自動恢復） | `systemctl status`：active (running) since 14:31:14 UTC，Main PID 1246 |
| 23:35:26–23:35:29 | subscriber 短暫斷線 3 秒後重連 | journal：disconnected → connected rc=Success |
| 23:36:41 / 23:41:07 | #15、#16 建立，ping 分別 23:37:01、23:41:34 入列，各有 1 則 github-actions 加密 ack | queue.jsonl；issues 頁留言數 |
| 23:58:25 | #17 `task-413b8906` 建立 | GitHub issue #17 Published 2026-12-25T15:58:25Z |
| 23:58:38 | #17 ping 入列（13 秒） | queue.jsonl ts 1798214318；journal queued ping |
| 23:58:43 | hook run `602049e3` 啟動，進入 execute | runtime.execute_resolve_runs |
| 23:59:05 | task id `413b8906cdb43311` 寫入 seen 清單（解密完成） | seen-task-ids.json mtime 15:59:05Z |
| 23:59 | 每日稽核啟動，發現 #17 無 ack、無對應聊天、門鈴聊天室閒置 | 稽核紀錄 |
| 12-26 00:02:28 / 00:02:42 | #18 建立，ping 入列（14 秒）；hook run `83eab5d0` 建立但排隊等待 | queue.jsonl；execute_resolve_runs pending、phase null |
| 00:06:23 / 00:06:34 | #19 建立（Sit 反映延遲、要求報告與修復），ping 入列（11 秒）；hook run `90783ac1` 排隊 | queue.jsonl；execute_resolve_runs |
| 00:08:43 | #17 的 hook run 失敗：`status=failed`、`last_error_stage=worker_timeout`、「timed out waiting for execute-resolve turn completion」 | execute_resolve_runs updated_at 16:08:43Z |
| 00:08:44 | 排隊中的 #18 run 開始 execute（距其 ping 入列約 6 分鐘） | execute_resolve_runs updated_at |
| 00:10:49 | 該 worker 回報：已解密 #18，並掃描撈到未 ack 的 #17、#19，要求主線路由＋ack | event-doorbell 聊天室 handoff |
| 00:11 | 主線開「munk-ai 研究」（#17）、「Custard 研究」（#18）新副聊天並派工；延遲報告貼在 event-doorbell 聊天室；三張加密 ack 推上 muse-outbox | 聊天清單（兩聊天 running，munk-ai 報告後續已產出）；outbox commit `b7eb331` |
| 00:11 後 | outbox workflow 投遞完成並清空 | outbox commit `c740af4`（delivered） |
| 00:12:28 | #19 的 hook run 結束為 noop（已被前一 worker 一併處理，無重複執行） | execute_resolve_runs completed_noop |

稽核同時確認：`cybernhl/apatch-kernelpatch-ports` open issues 為 0，無 device-info 或其他漏件；event-doorbell open 的 #15、#16 皆有加密 ack 且已路由執行。

## 根因分類

- **傳輸環節（GitHub Actions → MQTT broker → subscriber）：正常。** 三張 issue 的 ping 都在 11–14 秒內入列；subscriber 自 22:31 起持續 running，中途 3 秒斷線有自動重連、無 ping 遺失。
- **執行環節（hook worker）：故障。** #17 的 worker 解密後未在 10 分鐘上限內完成 execute 並交回結果，被 timeout 終止，且失敗後沒有任何重排／重撈機制——task 就此沉底，若非 Sit 開 #18、#19 帶來新的 ping 喚醒掃描，#17 會一直躺到下一次有人開 issue 或隔天稽核。
- **狀態設計：放大故障。** seen 在解密當下就標記，語意是「防重放」而非「已處理」；系統沒有 pending/acked 狀態，失敗的 run 不會留下可被下次喚醒發現的待辦痕跡（這次是靠 worker 自行掃描 GitHub 未 ack issue 才撈回，不是機制保證）。
- **序列化：放大延遲。** 同一 lane 的 hook run 依序執行，#18、#19 的喚醒被失敗的 #17 run 堵住約 6 分鐘。
- **不是判斷錯誤，也不是 Sit 的問題。** 沒有把「不用彈出」誤解成「不用做」；Sit 開 #19 是正確的升級反映，量測支持他的感受（約 13 分鐘沉默）。

## 影響

- #17（munk-ai 研究）延遲約 13 分鐘才 ack 與路由；#18、#19 連帶延遲約 9、5 分鐘。
- 無 task 遺失、無重複執行、無資料外洩；三張 task 最終都已路由／回覆，munk-ai 研究報告已產出，Custard 研究進行中。

## 修復與驗證

已完成（本次補處理）：

1. #17、#18、#19 解密、路由、加密 ack 全數補完（outbox `b7eb331` → delivered `c740af4`）。
2. 延遲量測報告已在 event-doorbell 聊天室交付 Sit（00:11）。
3. 本報告記錄根因與證據。

待落實（修復方式，需主線排程實作，驗證前不算修好）：

1. **先 ack 後做事**：worker 解密驗證後立刻推加密「已收到＋路由中」ack，研究完成再推第二則；Sit 不再面對沉默。
2. **seen 改狀態機**：task 狀態分 pending（已解密未 ack）／acked；worker timeout 或失敗時 pending 保留，下次喚醒優先重撈，不得沉底。
3. **每次喚醒掃描未 ack**：把本次靠自覺做的掃描變成固定步驟——喚醒時檢查近期 task issue 是否都有 ack，沒有就一併處理。
4. **本機被動警示**：未 ack 超過 5 分鐘即在本機警示（不增加 broker 流量，符合不浪費公眾資源的原則）。
5. **分段時間戳**：記錄 queue → wake → decrypt → ack 各段時間，延遲發生時能直接定位是哪一段，不靠事後拼湊。
6. **worker 執行紀律**：execute 階段只做解密、路由、ack 這類短工作；研究型任務一律交給所屬聊天室，不在 hook worker 內長跑，避免再撞 10 分鐘上限堵住整個 lane。
