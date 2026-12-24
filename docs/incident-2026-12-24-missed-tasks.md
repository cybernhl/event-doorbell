# 檢討報告：2026-12-24 加密 task #4 / #5 漏處理

## 事件

- issue #4 `task-d292e13c`（19:50 開啟，Moto 17303 boot.img 處理指令）：
  ping 有送達、hook 有喚醒、envelope 已解密（seen 清單 19:51 寫入），
  但沒有執行、沒有回覆，直到 21:53 Sit 本人檢查才發現。
- issue #5 `task-39ee84c0`（21:20 開啟，詢問 #4 為何沒回應）：
  ping 未入列（訂閱服務中斷，VM 更換後 21:49 才由 self-heal 重啟），
  同樣無人處理。

## 根因

1. **誤解指令（主因）**：Sit 說「收到 ping 可以不用彈出」，意思是不要在
   event-doorbell 聊天室顯示、改在所屬專案聊天室處理並以加密留言回覆。
   執行端把「不顯示」誤作「不處理也不回報」，handoff 被靜默吞掉。
2. **路由斷點**：hook worker 沒有 chat.send_message，無法自行轉交
   Moto/relay 聊天室；其摘要若只寫「無需通知」，主 agent 就不會接手。
   系統沒有「每張 task 必須有 ack」的閉環檢查。
3. **單點失效**：#5 的 ping 因訂閱服務中斷遺失，且沒有兜底檢查，
   漏 ping 等於漏 task。GitHub 未登入 API 另有 rate limit，
   不能只靠 API 輪詢。
4. **seen ≠ 已執行**：解密即寫入 replay seen 清單，之後重讀會被
   replay 擋下，容易誤判「已處理」。

## 修復（已上線）

- 閉環規則寫入 hook 指示：不顯示 ≠ 不處理；每張加密 task 必須
  解密、執行或路由到所屬聊天室、並以加密 outbox 留言 ack；
  worker 無法路由時摘要必須附完整解密內容並標 ACTION REQUIRED。
- 每日稽核（Sit 指定，取代高頻輪詢兜底）：每天 23:59 Asia/Taipei
  檢查 event-doorbell/apatch 是否有漏處理 task；發現有漏的，補處理
  並寫詳細檢討報告，區分判斷/理解錯誤與環節故障。
- replay 擋下時必須回收內容並確認是否真的執行+ack。
- #4 已合併到 Moto 聊天室處理（boot.img 同一連結），#4/#5 均已
  補加密回覆。

## 驗證

- 每日 23:59 稽核排程已建立（event-doorbell-daily-missed-check）。
- outbox 回覆 workflow delivered（留言已貼上）。
- 後續以真實新 task 驗證 ping 路徑在所屬聊天室執行並收到加密 ack；
  每日稽核若發現漏處理，檢討報告為驗收依據。
