# 檢討報告：2026-12-24 加密 task #7–#10 漏處理（每日稽核發現）

## 事件

- issue #7 `task-9923e465`（22:58 開啟，Android 模擬器 + kernel patch 進度）、
  #8 `task-a32c3b8b`（23:39，追問 #7 為何沒回應）、
  #9 `task-1b3f2286`（23:44，relay 第一代驗證平台）、
  #10 `task-d52b4ed3`（23:46，新開副聊天研究 DSH）：
  四張都沒有 github-actions[bot] 加密 ack，也沒有被執行或路由，
  直到 23:59 每日稽核（event-doorbell-daily-missed-check）檢查
  open issues 才發現。Sit 在 #8 已經自己追問，代表延遲已被他察覺。
- 同期 apatch-kernelpatch-ports open issues 只有 #1「Issue Test」
  （16:28，門鈴測試，已處理），無 device-info 漏件。
- #6 `task-3af15001`（22:03）正常：22:06 bot ack、outbox delivered。

## 證據（時間均 Asia/Taipei）

- GitHub Actions：四張 issue 的 `muse-ping` run（#10–#13）全部 success
  （22:58 / 23:39 / 23:45 / 23:46 開始，13–29 秒完成）。
  workflow 環節正常，ping 有發出。
- ping queue（`~/workspace/github-mqtt-ping/state/queue.jsonl`）：
  最後一筆是 22:13:39 apatch workflow_run；#7–#10 的 ping
  一筆都沒有入列，queue 共 15 筆、hook watermark processed=15。
- hook log（`~/hooks/logs/github-mqtt-ping.jsonl`）：
  22:24:19 之後完全沒有 hook 執行紀錄，直到 23:59:35 才恢復
  （間隔 5,716 秒，約 95 分鐘）；恢復那筆 log 顯示
  「subscriber service was inactive, attempted reinstall」。
- 訂閱服務：`muse-github-mqtt-ping.service` 於 23:59:36 才啟動
  （systemd Active since 15:59:36 UTC），23:59:38 connected rc=Success；
  重連後 broker 沒有補送中斷期間的四筆 ping（queue 仍 15 筆）。
- seen 清單在稽核解密前最後修改 22:04（#6），#7–#10 的 id 不在清單內，
  證明不是「解密了沒執行」，是根本沒收到。

## 根因分類

1. **環節故障：hook/訂閱服務中斷（主因），不是判斷/理解錯誤。**
   22:24–23:59 之間 hook 本身沒有在跑（VM/主機層中斷，
   與當天稍早 18:46–19:43、20:40–21:49 兩次 hook 空窗同型），
   訂閱服務隨之不在線。四筆 ping 發出時無人接收。
2. **self-heal 的結構性盲點**：self-heal 邏輯寫在 hook script 裡，
   hook 不跑就沒人修訂閱服務；23:59 hook 恢復後 self-heal 立即生效
   （23:59:36 服務啟動），證明修復邏輯本身沒壞，缺的是觸發者。
3. **broker 離線補送不可靠**：訂閱端用 clean_session=False + QoS 1，
   但公共 broker（broker.emqx.io）在約 95 分鐘離線後沒有補送。
   當天 16:03 的短暫阻擋有補送成功，長離線則沒有——
   不能把公共 broker 的 session 保留當作保證。
4. 這次不是 Sit 的問題，也不是「不顯示」誤解重演：
   task 根本沒有送達執行端。每日稽核按設計抓到了，
   但代價是最長約 1 小時的延遲（#7 22:58 → 00:0x 補處理）。

## 影響

- 四件工作延遲約 15–65 分鐘才開始；Sit 在 #8 追問，
  與 #4/#5 事件同樣是「沒回應」體驗，信任成本重複發生。
- 無資料遺失：issue 本體在 GitHub 上，解密與補處理都成功。

## 修復與驗證（已完成）

- 00:0x 稽核解密 #7–#10（AES-GCM 驗證通過，id 與標題一致），
  分別路由：#7 模擬器 → 「在 Linux 上測試 Android 模擬器」副聊天、
  #7 kernel patch 進度 + #8 → Moto 聊天室、#9 → relay 聊天室、
  #10 → 主線新開 DSH 副聊天。
- 四張 issue 均已加密 outbox ack（muse-outbox `5fac3c4`，
  workflow delivered `21ae780`，bot 留言已貼上）。
- 訂閱服務目前 active、已連線；hook 每 15 秒正常執行中。

## 後續建議（待 Sit 決定，未自行變更設計）

- Sit 已明確拒絕高頻輪詢兜底，本報告不重提輪詢。
- 可考慮的非輪詢強化：(a) 訂閱服務改由 systemd timer 或
  獨立 watchdog 保活，不依賴 hook 觸發 self-heal；
  (b) 換有 session 保留保證的 broker 或自架 broker；
  (c) 每日稽核維持，作為最後防線（本次證明有效）。
  在 Sit 決定前，維持現設計：ping 即時門鈴 + 每日 23:59 稽核。
