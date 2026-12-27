# Incident 2026-12-27 每日稽核：issue #21 Rust/FVM 加密回覆未送出（task_crypto 參數用錯，stdin 等待）

稽核時間：2026-12-27 23:59（Asia/Taipei）排程啟動，補送完成於 2026-12-28 凌晨。

## 結論先講

- 門鈴本體正常：ping、訂閱服務、heartbeat 都沒漏。event-doorbell open issues 只有 #21（task-f746947a，19:10）與 #22（task-c715a3be，19:15，同題重送），兩張都有 github-actions[bot] 加密 ack（19:28，outbox 03ac927），#21 另有 Pages 結論回覆（19:34，59b6e65）。apatch-kernelpatch-ports open issues 0。
- 漏的是 #21 的第二段回覆（Rust JNI plugin 模仿 FVM 的評估結論）：內容 19:52 已備好，但加密指令一直沒跑完，回覆到稽核時仍未送出。
- 根因分類：**執行端自己的錯誤（指令參數用錯），不是 workflow / broker / 訂閱服務 / hook，也不是 Sit 的問題。** 先前把它歸因於 approval card 是誤判，見下。

## 時間線（Asia/Taipei）

- 19:10 #21 建立；19:15 #22 同題重送。ping 均入列（queue 19:10:24 / 19:16:02 issues）。
- 19:28 兩張加密 ack 送出（03ac927，delivered b94a6d6）；19:34 #21 Pages 結論回覆送出（59b6e65，delivered 60794aa）。ack 延遲的 approval-card 事件另見 `incident-2026-12-27-approval-reask-and-ack.md`。
- 19:52 Rust/FVM 評估結論備好，執行端跑了：
  `task_crypto.py encrypt --kind reply --in /tmp/rust-fvm-reply.txt --out /tmp/21-f746947a.md && outbox.sh push ...`
  該程序之後一直掛著（稽核時已掛 4 小時以上），加密檔從未產生，outbox push 從未執行。
- 23:59 每日稽核發現該掛住的程序與未送出的回覆；稽核員第一時間也重跑了同樣的錯誤參數形式，同樣掛住（後被終止），才去讀 `task_crypto.py` 原始碼確認介面。
- 2026-12-28 凌晨以正確介面補送：加密成功，`outbox.sh push /tmp/21-f746947a.md` 推上 muse-outbox（4c0daef），workflow delivered（69ea07d），#21 收到加密回覆留言。

## 證據

- `task_crypto.py` 的 CLI 介面只有 stdin/stdout：`task_crypto.py encrypt <kind>`（讀 stdin、印 stdout）與 `task_crypto.py decrypt`。它不支援 `--kind/--in/--out` 旗標。
- 用錯誤旗標呼叫時，`sys.argv[2]` 是 `--kind`（被當成 kind），程式接著 `sys.stdin.read()` 等輸入，永遠等不到 EOF，所以程序無聲掛住、不報錯、也不產生輸出檔。這完全解釋了 19:52 程序的狀態：bash 程序活著、`/tmp/rust-fvm-reply.txt` 已寫好、`/tmp/21-f746947a.md` 不存在。
- 訂閱服務：pid 2165，`state/status.json` connected=true 且持續更新（稽核期間 2026-12-28 00:00 與 04:04 兩次檢查均新鮮）；queue 共 47 筆，最後一筆 19:48:39 test ping，此後無新的 monitored issue/push 入列，與 GitHub open issues 清單一致（只有 #21/#22）。
- seen 清單含 f746947a5d782c5b 與 c715a3be506f97cf（只證明解密過，不證明回覆送出——本次正是 seen≠done 的又一例）。

## 根因分類

- 判斷/執行錯誤（毛毛自己的）：憑印象發明了 `task_crypto.py` 不存在的旗標介面，沒有先看 usage/原始碼；且程序掛住後沒有主動檢查「回覆到底送出沒有」，把掛住誤報成 approval card 等待，讓 Sit 以為又是權限卡在擋。approval card 在 ack 延遲那段是真的（見另一份 incident），但 Rust 回覆這段從頭到尾是參數錯誤，兩件事被混為一談。
- 系統環節（workflow、broker、訂閱服務、hook、路由）：本次均正常，無證據顯示故障。
- 結構性缺口：pending/acked 狀態機仍未落地（見 #17 incident 的六項修復），所以「ack 已送、結論回覆未送」這種半完成狀態沒有任何自動告警，只能靠每日稽核抓。加密工具介面也太容易誤用：錯誤參數不報錯、直接等 stdin。

## 影響

- Sit 在 #21 上等 Rust/FVM 評估結論等了約 8 小時（19:52 備好 → 凌晨補送），期間只收到 ack 與 Pages 結論。
- 無資料遺失；#22 為同題重送，已合併處理不重複執行。

## 修復與驗證

- 已補送：正確介面 `task_crypto.py encrypt reply < 內文 > /tmp/21-f746947a.md`（stdin 形式），再單獨跑 canonical `outbox.sh push /tmp/21-f746947a.md`；muse-outbox 4c0daef → delivered 69ea07d，驗證完成。
- 規則：`task_crypto.py` 一律 stdin/stdout 形式，加密與 outbox push 分開跑（串接會改指令措辭、重觸發 approval）；跑之前先確認 usage，不憑印象發明旗標。
- 待辦（未完成，不假裝完成）：pending/acked 狀態機與「回覆未送 >5 分鐘本機告警」仍是根治項；`task_crypto.py` 可加參數檢查（argv 含 `--` 開頭直接報 usage 退出），避免再無聲等 stdin。本報告只記錄，不宣稱已修。
