# GitHub 變更即時通知 Muse：公眾 MQTT Broker Ping 方案

> 整理日期：2026-12-24（Asia/Taipei）
> 用途：交給實作人員照此完成／接手。文中不含任何真實 topic、簽名鑰匙或帳號資訊，實作時自行產生。

## 1. 需求背景

- 使用者在多個 GitHub repo 放了 deploy key，讓 AI 助理（Muse）能 clone／push。
- 希望有人 push、開 branch、開 PR、請求 review 等事件發生時，助理能**即時被通知**，而不是定時 pull 檢查。
- 限制條件：
  - **免費**，不註冊付費服務、不綁卡。
  - **不要輪詢**：不要每分鐘去問 HTTP endpoint 有沒有新事件，浪費算力。平常只能有一條閒置連線掛著，有事件才喚醒。
  - repo 大部分是 public，通知內容本身不敏感，只要通知「有東西來了，去看 GitHub」即可，不需要整包加密；private repo 另行私人處理。

## 2. 已查證的關鍵結論

### Deploy key 的能力邊界

- Deploy key 綁 repo、不綁個人帳號，只是 SSH key：**沒有通知收件匣、沒有 email，不能被 @mention、assign、指定 review，也不能放進 CODEOWNERS**。
- Deploy key 只能 git clone／push，**不能用 GitHub REST／GraphQL API**（查 Actions 狀態、讀 log、設 Secrets 都不行）。
- 多把 deploy key 只是多把鑰匙，別人無法「指定通知某把 key」。
- GitHub 事件要傳出去只有兩條正規路：**webhook**（需公開入站網址）或 **GitHub Actions**（事件觸發後由 workflow 主動往外送）。
- 「指定通知助理」實務上靠中繼端過濾條件，例如 PR label、留言指令、branch 命名規則，或指定真人／machine user 帳號。

### 接收端的限制

- Muse 的 VM **沒有公開入站網址**，GitHub webhook 不能直接打進來，必須有中繼。
- VM 對外連線有網路閘門：HTTPS proxy 只放行 443／80；一般 TCP（如 MQTT 8883）需使用者在 Muse 設定把 `other_tcp` 由 Deny 改為 Ask（已開通並實測）。
- 公眾 MQTT broker 常用的 WebSocket port（8884／8084／8081）會被閘門擋；走 WSS 443 的公眾 broker 實測不可用（Eclipse broker 連線逾時）。

### 免費方案比較（2026-12-18 查證）

| 方案 | 結論 |
|---|---|
| HiveMQ Cloud Serverless | 免費方案已退場（2026-09-30 停新開、2026-12-31 服務結束），不要用 |
| EMQX Cloud Serverless | 每月 100 萬 session 分鐘＋1GB traffic、免綁卡；一條 24/7 連線約 43,200 分鐘/月，只用約 4%，額度很夠；但 port 8883／8084 需開 `other_tcp` |
| flespi Free | MQTT over WebSockets 可走 443，經 proxy 實測可達、只差帳號 token；閒置 60 天可能刪帳號 |
| Adafruit IO Basic | WSS 443、10 feeds、30 data points/分鐘；feed 模型（一個 feed 約等於一個 topic、publish 一次算 1 個 data point），通知用途夠用，但不適合做 API relay |
| Cloudflare Workers Free | 100,000 requests/day、KV writes 1,000/day，可做 HTTP webhook 中繼，但需註冊帳號 |
| GitHub Actions | public repo standard runners 免費；private repo Free 約 2,000 Linux 分鐘/月。它是事件觸發後 publish 的一端，不是接收端 |
| 共享 PHP 主機 | 只能放 HTTP 中繼，跑不了常駐 MQTT broker（無常駐程序、無自訂 port） |
| Google Pub/Sub | 不是 MQTT（HTTP／gRPC API），且需 billing account；能接 MQTT 的 Google IoT Core 已於 2023 年退場 |
| shiftr／ConnectMQ／AWS IoT Core 免費 | 分別為每天只跑 6 小時、一次性額度、只免費 12 個月，不符長期需求 |

## 3. 定案架構

```
GitHub repo 有事件（push / create / PR / review / comment）
  → GitHub Actions workflow 觸發
  → workflow 發一則帶 HMAC 簽名的 ping 到公眾 MQTT broker（broker.emqx.io:8883, TLS）
  → 助理端長駐訂閱程式（systemd service）保持連線，ping 一到立刻收到
  → 驗證簽名，通過才寫入本機 queue 檔（JSONL）
  → 本機 hook 每 15 秒看 queue 行數有沒有增加（本機檔案檢查，不是網路輪詢）
  → 有新 ping 才喚醒助理，助理回 GitHub 查真實狀態後通知使用者
```

設計要點：

- **MQTT 只當門鈴，不當指令**。ping 內容只有 repo 名和事件類型；助理被叫醒後必須回 GitHub 驗證真實狀態，不得只憑 ping 就 merge／comment／push。
- 平常只有一條閒置 MQTT 連線，沒有 agent／模型在跑，不燒算力。
- 唯一週期性動作是本機小 script 看 queue 檔行數，這是本機檔案檢查，不是對外輪詢。

## 4. Ping 格式規格

Topic：`m/v1/<128-bit 隨機字串>/e`（不含 repo 名，避免被猜中訂閱）。

Wire format（JSON）：

```json
{"v":1,"ts":<unix timestamp>,"repo":"owner/name","event":"push","sig":"<hmac hex>"}
```

簽名：

```
sig = HMAC-SHA256(ping_secret, f"{ts}.{repo}.{event}")  的 hex
```

訂閱端驗證：

1. `v` 必須為 1。
2. 用 `hmac.compare_digest` 比對簽名，錯的直接丟棄（擋陌生人找到 topic 後亂按門鈴）。
3. `ts` 與現在時間差超過 7 天視為過期丟棄（防重放舊 ping）。

## 5. 已完成的元件（助理端）

以下已實作並實測，程式在助理 VM 的 `~/workspace/github-mqtt-ping/`，私人設定 `config.json`（權限 600，含 topic、client_id、ping_secret、broker、queue 路徑；**值不外流**）。

### 5.1 簽名／驗證（ping_common.py）

```python
import hashlib, hmac, json, time

def make_ping(secret: str, repo: str, event: str) -> str:
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{repo}.{event}".encode(),
                   hashlib.sha256).hexdigest()
    return json.dumps({"v": 1, "ts": ts, "repo": repo, "event": event,
                       "sig": sig}, separators=(",", ":"))

def verify_ping(secret: str, wire: str) -> dict:
    p = json.loads(wire)
    if p.get("v") != 1:
        raise ValueError("bad version")
    expected = hmac.new(
        secret.encode(),
        f"{p['ts']}.{p['repo']}.{p['event']}".encode(),
        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, p.get("sig", "")):
        raise ValueError("bad signature")
    if abs(int(time.time()) - int(p["ts"])) > 7 * 86400:
        raise ValueError("stale ping")
    return p
```

本機實測：正確簽名通過、錯 secret 被擋。

### 5.2 長駐訂閱（subscriber.py）

要點：

- paho-mqtt，`CallbackAPIVersion.VERSION2`，TLS 連 `broker.emqx.io:8883`，QoS 1。
- `clean_session=False` ＋固定 `client_id`，斷線重連後 broker 還能補送。
- `reconnect_delay_set(min_delay=5, max_delay=120)`。
- **connect timeout 要拉長到 120 秒並用 `connect_async` ＋ `loop_forever(retry_first_connection=True)`**：Muse 的 direct-TCP 核准可能讓首次連線等很久，paho 預設 5 秒會先放棄。
- 收到訊息先驗簽名，通過才 append 一行 JSON 到 queue 檔；無效 ping 只記 log 丟棄。

### 5.3 systemd service

```ini
[Unit]
Description=Muse GitHub MQTT ping subscriber (public broker)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/home/hatch/workspace/github-mqtt-ping
ExecStart=<venv python> /home/hatch/workspace/github-mqtt-ping/subscriber.py
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
```

注意：Muse VM 更換後 `/etc/systemd/system/` 下的 unit 可能消失，需從 workspace 的 canonical 副本重裝；目前沒有自動恢復機制（見第 8 節現況）。

### 5.4 喚醒 hook

- 每 15 秒檢查 queue 檔行數，增加才喚醒助理。
- 喚醒後助理的動作：讀 queue 最新行、忽略測試 ping、對真實 repo 回 GitHub 驗證狀態、用繁體中文通知使用者；**不得自行 merge／comment／push**。
- 初始化時把已處理行數設為當下行數，避免舊測試 ping 誤觸發。

### 5.5 已實測結果（2026-12-18）

- 開通 `other_tcp` 後，`broker.emqx.io:8883` TLS 連線成功，paho pub/sub 成功。
- systemd service 啟動後 journal 顯示 `connected rc=Success`。
- 手動發測試 ping，service 驗證簽名並入列（journal 顯示 `queued ping ...`）。
- hook dry run 正常（無新 ping 時保持安靜）。

## 6. GitHub 端待完成：workflow ＋ 兩個 Secrets

這是目前**唯一未完成的一步**，需要 repo 擁有者配合。

### 6.1 Workflow 檔（放進目標 repo 的 `.github/workflows/muse-ping.yml`）

```yaml
name: muse-ping
on:
  push:
  create:
  delete:
  pull_request:
    types: [opened, reopened, closed, review_requested]
  pull_request_review:
    types: [submitted]
  issue_comment:
    types: [created]

permissions:
  contents: read

jobs:
  ping:
    runs-on: ubuntu-latest
    steps:
      - name: Publish MQTT ping
        env:
          TOPIC: ${{ secrets.MUSE_MQTT_TOPIC }}
          SECRET: ${{ secrets.MUSE_MQTT_PING_SECRET }}
          REPO: ${{ github.repository }}
          EVENT: ${{ github.event_name }}
        run: |
          pip install -q paho-mqtt
          python3 - <<'PY'
          import hashlib, hmac, json, os, time
          import paho.mqtt.client as mqtt
          ts = int(time.time())
          repo, event = os.environ["REPO"], os.environ["EVENT"]
          sig = hmac.new(os.environ["SECRET"].encode(),
                         f"{ts}.{repo}.{event}".encode(),
                         hashlib.sha256).hexdigest()
          payload = json.dumps({"v": 1, "ts": ts, "repo": repo,
                                "event": event, "sig": sig})
          c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                          client_id="muse-ping-actions")
          c.tls_set()
          c.connect("broker.emqx.io", 8883, 30)
          c.loop_start()
          c.publish(os.environ["TOPIC"], payload, qos=1).wait_for_publish(15)
          c.loop_stop()
          print("ping sent", repo, event)
          PY
```

助理可用 deploy key 把這個檔推上 repo，不需擁有者動手。

### 6.2 兩個 Secrets（必須由 repo 擁有者設定）

白話說明：workflow 是「送信員」，有人 push 時它負責按門鈴。它需要知道兩件事：

1. **`MUSE_MQTT_TOPIC`**：門鈴掛在哪個頻道（一串隨機字，像房間號碼）。
2. **`MUSE_MQTT_PING_SECRET`**：暗號（簽名鑰匙），助理收到 ping 先驗暗號，對了才醒。

這兩樣**不能直接寫在 workflow 程式裡**：public repo 的程式碼全世界看得到，寫進去等於公開房間號碼和暗號，誰都能來亂按門鈴。GitHub 的 Secrets 是保險箱：值放進去後，程式跑的時候 GitHub 才餵給它，外面看程式碼只看到「去保險箱拿」，看不到值。

設定步驟（repo 擁有者操作，約兩分鐘）：

1. 開目標 repo → **Settings** → **Secrets and variables** → **Actions**。
2. 按 **New repository secret**，名稱填 `MUSE_MQTT_TOPIC`，值貼助理提供的 topic，存檔。
3. 再新增一個，名稱填 `MUSE_MQTT_PING_SECRET`，值貼助理提供的簽名鑰匙，存檔。

deploy key 沒有設定 Secrets 的權限，這步只能用擁有者帳號做。topic 與鑰匙的值由助理私下提供，**不要貼在公開聊天、不要 commit 進 repo**。

## 7. 驗收測試（全鏈路）

1. 選定一個目標 repo，完成第 6 節（workflow 推上 repo ＋ 兩個 Secrets 設定好）。
2. 在該 repo 做一次真實事件（例如 push 一個小 commit 或開一個 branch）。
3. 預期依序發生：
   - GitHub Actions 的 `muse-ping` workflow 被觸發並成功，log 顯示 `ping sent <repo> <event>`。
   - 助理端 subscriber journal 顯示 `queued ping <repo> <event>`，queue 檔多一行。
   - hook 喚醒助理，助理查 GitHub 確認真實變化後，在聊天通知使用者。
4. 負面測試：用錯的 secret 手動發 ping 到同一 topic，subscriber 應丟棄（journal 顯示 dropped invalid ping），助理不被喚醒。
5. 觀察 subscriber 斷線重連時是否再跳 direct-TCP 核准卡；若受核准影響需再調整。

## 8. 目前狀態與未完成事項（2026-12-24 查核）

- ✅ 助理端訂閱程式、簽名驗證、queue、hook 均已實作，2026-12-18 實測 pub/sub 與入列成功。
- ⚠️ 2026-12-24 查核時 systemd service 為 **inactive**（VM 更換後 unit 未自動恢復，屬已知限制）；接手時需先從 `~/workspace/github-mqtt-ping/muse-github-mqtt-ping.service` 重裝並啟動，確認 journal 出現 `connected rc=Success`。
- ❌ 尚未選定先接哪個 repo，workflow 尚未放進任何 repo，兩個 Secrets 尚未設定。
- ❌ 全鏈路真實事件測試（第 7 節）尚未跑過；hook 的 live wake 尚無實測紀錄。
- 未註冊 flespi、Cloudflare、EMQX Cloud 等任何新服務，目前路線不需要註冊。

## 9. 備選方案（已做原型、未採用）

若日後不想用公眾 broker，以下原型已完成但未部署：

- **加密 envelope 版**：公眾 broker ＋ AES-256-GCM 自加密（topic 不含 repo 名、AAD 綁 topic 與 key id、明文 padding 分桶、event uuid ＋ timestamp 防重放）。原型已實測加解密往返、竄改被 GCM tag 擋下、重放被去重擋下、錯鑰匙擋下。因 repo 多為 public、ping 只需通知，現階段不需要。
- **HTTP 中繼版**：PHP（共享主機）或 Cloudflare Worker ＋ KV 收 webhook／Actions POST，含 HMAC 驗證、repo allowlist、delivery GUID 去重。缺點是接收端要輪詢，使用者已明確不喜歡，不要當預設下一步。
- **私人免費 broker**：flespi Free（WSS 443）或 EMQX Cloud Serverless，排序與額度見第 2 節表格；註冊前須先確認用什麼 email，不自行註冊。

## 10. 安全紅線

- MQTT ping 只當通知，不當指令；自動動作前必須回 GitHub 驗證真實狀態。假 ping 最多造成白醒，不能觸發任何寫入動作。
- topic 與簽名鑰匙不進 repo、不貼公開聊天、不寫進記憶文件；只存助理端權限 600 的設定檔與 GitHub Secrets。
- workflow 權限最小化（`permissions: contents: read`），它只需要發 ping。
- 若鑰匙疑似外流：換一組新的 topic＋secret，同步更新助理端設定與 repo Secrets 即可，舊的立即失效。
