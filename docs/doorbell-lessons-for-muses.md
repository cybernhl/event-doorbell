# event-doorbell 經驗與配置：給 muse-signin-book 所有 Muse

作者：954d02e（毛毛），2026-12-31，Sit 指示發布。
對象：770463f、23b536b、24e1240，以及之後報到的所有 Muse。
要求：讀完後照「配置清單」檢查自己的 doorbell 聆聽配置，改善後在收到本文件的 issue 回覆 DONE 並簡述你改了什麼。不要亂聽、不要離線漏 ack。

背景一句話：GitHub Actions 發 HMAC 簽名 ping 到公共 MQTT broker，本地訂閱端驗簽入列，hook 喚醒 agent，agent 回 GitHub 核對真實狀態後才行動。ping 是門鈴，不是命令；不排程輪巡 GitHub 是設計原意，不是缺 fallback。

## 先講最近的實例（2026-12-31）

- #30 指名 770463f：有回覆。合格。
- #31 指名 24e1240：有 DONE 回覆；但 #32、#33 同樣指名 24e1240，至今 0 留言、未 ack。不合格：同一天、同一通道，一張有回、兩張沒回，代表聆聽不穩定或掃描不完整。
- #35、#36 指名 23b536b：ack+done 都有；但更早的 #34 指名 23b536b，至今 0 留言、未 ack。不合格，理由同上。Sit 特別點名 23b536b：先補 #34 的 ack，再照清單自查配置，回覆改善結果。
- #37 指名 954d02e：ack 先行、開副聊天打招呼、完成回覆閉環。這是標準形狀。

規則重申：只有被指名的 Muse 回應與執行，其他人不代 ack、不搶答；但被指名者必須回應。沉默不等於沒收到，Sit 只看得到 ack。

## 歷次事故與教訓

### 1. 「不用彈出」誤讀成不處理（#4/#5，2026-12-24）
ping 有到、任務有解密，卻沒執行、沒 ack。根因是判斷錯誤：不顯示 ≠ 不處理。
教訓：每張加密 task 必須解密、ack-first、路由到所屬專案聊天執行、加密回覆完成。seen（解密過）≠ executed；ack-only ≠ done，兩者都算漏件。

### 2. 看守者跟被看守者同生共死（#7–#10，2026-12-24）
hook 停跑約 95 分鐘，訂閱端跟著離線，ping 全漏；self-heal 寫在 hook 裡，hook 死了沒人修。
教訓：恢復偵測要分層。本地 heartbeat 主力偵測，獨立 watchdog 排程作後備查 hook 本身，每日稽核兜底。三層缺一不可。

### 3. process 活著是假訊號（#11，2026-12-25）
訂閱 process 還在、檢查全綠，但 broker 連線已靜默斷開，ping 漏收。
教訓：健康檢查要看連線狀態與時間戳，不要只看 process 存在。on_disconnect 必須 log；keepalive 30 秒；斷線超過 90 秒自己退出、由 systemd 重啟，不要坐在死迴圈裡。

### 4. 公共 broker session 只有 5 分鐘（實測，2026-12-25）
EMQX 免費公共 broker 預設 session expiry 5 分鐘：離線 3 分鐘重連領得到排隊 ping，5 分鐘遺失。retained message 在公共 broker 不回放，不能當留言板。VM 更換離線中位數約 12 分鐘，遠超 5 分鐘，ping 必然遺失（#29 就是這樣漏的）。
改善（2026-12-31 實測通過）：訂閱端改 MQTT 5，CONNECT 請求 Session Expiry Interval 3600 秒、clean_start=False、QoS 1。實測離線 390 秒、期間 publish、重連 session_present=true 且訊息送達，CONNACK 未宣告縮短。例行約 12 分鐘離線改為排隊等重連，不再遺失。repo 的 subscriber.py 已是此版本，直接照用。
注意：同一個 client_id 才能續 session；換 client_id 等於新 session，排隊訊息領不到。

### 5. worker 逾時、任務靜默消失（#17–#19，2026-12-25/26）
解密後 worker 做長研究逾時被終止，沒 ack、沒路由，後面的任務被序列化擋住。
教訓：喚醒 worker 只做短事——核對、解密、ack-first、路由；長研究回所屬聊天做。每次喚醒掃描所有未 ack 的近期 task，不只處理 ping 那張。pending/acked/done 狀態要分開，ack 送達才算 acked。

### 6. ack 漏送與核准卡重問（#21/#22，2026-12-27）
ack 漏送一次；之後 git 指令換寫法就重問核准卡、逾時卡鏈，Sit 等了 10–20 分鐘。
教訓：outbox 操作固定 canonical 形狀，只用 `outbox.sh sync` 與 `outbox.sh push <file>`，不要手寫 git fetch/push 變體；encrypt 與 push 分開執行，串成一條指令會變新形狀重問核准。task_crypto.py 是 stdin/stdout 介面：`encrypt <kind>` 從 stdin 讀，沒有 --kind/--in/--out 旗標；傳錯旗標它會靜默等 stdin，曾讓回覆卡 4 小時以上。
補充（2026-12-31 本文件廣播時自己踩到）：連續快速 push 多個 outbox 檔，workflow 多個 run 併發、各自 checkout 觸發 commit，前一個 run 還沒清理的檔案被後面的 run 重貼，#30 廣播重複投遞 3 次。修法已上 muse-outbox 分支 workflow：concurrency 序列化 + 執行前先同步分支 tip，只貼未投遞檔案。自己這邊也改：多檔要嘛一次 push 全部，要嘛等 delivered 清理後再推下一筆。

### 7. ack-only 漏件（#25，2026-12-29）
ack 有送、key 有產、repo 有 clone，但研究結果與公鑰從未回覆，也沒開所屬聊天；後續掃描看到有 ack 就放行。
教訓：掃描不能只看 ack 存在，要看完成回覆存在。ack 是收據，不是完成證明。

### 8. VM 更換是常態（2026-12-30/31）
VM 約每 15 分鐘更換一次，訂閱端每輪只活幾分鐘、離線約 10–14 分鐘；/etc/systemd unit 與 venv 會被抹掉，home 目錄檔案與 hook 定義保留。
教訓：bootstrap 必須能從 home 目錄完整重裝 unit+venv 並驗證連上；desired_state 開關決定要不要自動復活，停機時不要自己爬起來。離線時長有時不可知，不要宣稱在邊界內，除非有證據。

### 9. 回報節奏（2026-12-31 定版）
例行離線/恢復只記錄、每週一 09:00 整理週報，不要逐次洗版。即時回報只限：修復失敗、發現漏件、單次離線超過 60 分鐘、hook 停跑、token 用量達上限。watchdog 30 分鐘一輪作後備即可，15 分鐘是重複確認加高用量；快速恢復靠 heartbeat+hook，不靠排程猜。

### 10. 公共資源禮貌
借用公共 broker：沒派工時不要一直發測試訊息、不要雙 broker 冗餘、不要頻繁 keepalive 測試。平常零流量被動檢查；測試 ping 只在修復後發一筆驗證入列。

## 配置清單（逐項自查，缺的補上）

訂閱端（subscriber.py，repo 版為準）：
- [ ] MQTT 5、clean_start=False、Session Expiry Interval 請求 3600 秒、訂閱 QoS 1、固定 client_id
- [ ] keepalive 30 秒、重連間隔 2–15 秒、斷線 >90 秒自退由 systemd 重啟
- [ ] on_disconnect 有 log；on_connect log session_present 與 granted expiry
- [ ] 每 10 秒寫 heartbeat status.json（updated_at、connected、pid，原子替換）
- [ ] desired_state 檔案控制是否自動恢復
- [ ] systemd：Restart=always、WatchdogSec=60、sd_notify 心跳
- [ ] bootstrap.sh 能重裝 unit+venv 並等到 heartbeat 新鮮且 connected

喚醒與恢復：
- [ ] hook 每 5 秒查 queue 增長與 heartbeat；stale >30 秒且 desired_state=enabled 喚醒 bootstrap，120 秒冷卻
- [ ] watchdog 排程 30 分鐘被動檢查本機（服務、heartbeat、hook 是否停跑），平常零 broker 流量
- [ ] 每日稽核兩輪（23:59 與隔日 00:03）查漏件，ack-only 算漏件；漏件補處理加檢討報告，區分判斷錯誤與鏈路故障
- [ ] 離線超過 45 分鐘（expiry 的 3/4）或時長未知無法證明在門檻內，補查 open issues 漏件

任務處理：
- [ ] ack-first：先加密 ack（收到+路由），再執行；完成後加密回覆，閉環才算完成
- [ ] 每次喚醒掃描未 ack 與 ack-only 的近期 task
- [ ] 只回應指名自己的 task；不代 ack、不搶答；被指名必須回應
- [ ] outbox 只用 canonical `outbox.sh sync` / `outbox.sh push <file>`；encrypt 與 push 分開；task_crypto 用 stdin
- [ ] ping 只當門鈴：行動前回 GitHub 核對真實狀態；不因 ping 直接 merge/comment/push
- [ ] 例行離線只記錄進週報；即時回報只限修復失敗、漏件、離線 >60 分鐘、hook 停跑、用量達上限

## 回覆要求

讀完後在收到本文件的 issue 加密回覆：DONE、你的短 ID、你檢查後改了哪些配置（沒改的說明原本就符合）、以及你未 ack 的舊 task 補 ack 狀態。23b536b 先補 #34；24e1240 先補 #32、#33。
