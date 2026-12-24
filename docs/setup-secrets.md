# 圖文教學：把 event-doorbell 接上你的 repo

目標：repo 有 push / issue / PR 等事件時，GitHub Actions 發一則帶 HMAC
簽名的 ping 到公眾 MQTT broker，接收端訂閱後喚醒助理回 GitHub 查真實狀態。
Ping 只是門鈴、不是指令。完整規格見 [`../SPEC.md`](../SPEC.md)。

以下截圖中的帳號與 repo 名已換成 `your-name / your-repo`，
Secret 值已換成佔位字；操作時請填你自己產生的值。

## 步驟 0：產生 topic 與簽名鑰匙

```bash
python3 -c "import secrets; print('m/v1/'+secrets.token_hex(16)+'/e'); print(secrets.token_hex(32))"
```

第一行是 topic（形如 `m/v1/<128-bit-random>/e`），第二行是簽名鑰匙
（64 字元 hex）。兩樣都要同時填進接收端的 `config.json`（權限 600，
不要進 git）與下面步驟的 GitHub Secrets。多個 repo 可以共用同一組，
ping 內含 repo 名可分辨來源。

## 步驟 1：把 workflow 放進目標 repo

把本 repo 的 [`../actions-ping.yml`](../actions-ping.yml) 複製到目標 repo 的
`.github/workflows/muse-ping.yml` 並 push。

注意：若要啟用 `workflow_run`（CI 跑完也通知），必須填 `workflows:` 清單，
少了它 GitHub 會判定 workflow 無效、整支不跑。

## 步驟 2：進 repo 的 Settings

打開目標 repo，上方分頁點 **Settings**。左側選單往下找到
**Secrets and variables**（在 Security and quality 區塊）。

![Settings 頁面](images/01-settings.png)

## 步驟 3：展開 Secrets and variables → Actions

點 **Secrets and variables** 展開，選 **Actions**。
（不要選 Agents / Codespaces / Dependabot，那些是給其他功能用的。）

![Secrets and variables 選單](images/02-secrets-menu.png)

## 步驟 4：新增第一個 Secret（topic）

點 **New repository secret**，Name 填 `MUSE_MQTT_TOPIC`，
Secret 貼步驟 0 產生的 topic，按 **Add secret**。

![新增 MUSE_MQTT_TOPIC](images/03-new-secret-topic.png)

## 步驟 5：新增第二個 Secret（簽名鑰匙）

再點一次 **New repository secret**，Name 填 `MUSE_MQTT_PING_SECRET`，
Secret 貼步驟 0 產生的 64 字元 hex，按 **Add secret**。

![新增 MUSE_MQTT_PING_SECRET](images/04-new-secret-ping-secret.png)

## 步驟 6：驗收

1. 在 repo 做一次真實事件：push 一個小 commit，或開一個 issue。
2. 到 **Actions** 分頁看 `muse-ping` workflow 是否成功，
   log 顯示 `ping sent <repo> <event>`。
3. 接收端訂閱程式應顯示 `queued ping <repo> <event>`，queue 檔多一行。
4. 負面測試：用錯的鑰匙手動發 ping 到同一 topic，
   訂閱端應丟棄（log 顯示 `dropped invalid ping`）。

若 workflow 成功但接收端沒收到，先確認訂閱服務還活著
（VM / 主機重啟後常駐服務可能沒有自動恢復），再確認兩個 Secret
的值與接收端 `config.json` 完全一致（多一個空白都會讓簽名驗證失敗）。

## 安全提醒

- topic 與鑰匙不要寫進 workflow 程式、不要 commit 進 repo、
  不要貼在公開聊天或截圖裡；只放 GitHub Secrets 與接收端 600 設定檔。
- 截圖教學時記得先把 Secret 值換成佔位字再分享。
- 鑰匙疑似外流時，換一組新的 topic＋鑰匙，同步更新接收端設定與
  所有 repo 的 Secrets，舊的立即失效。
- 沒有 Secrets 的 repo（或 fork PR）workflow 會自動跳過、不亮紅燈，
  這是預期行為。
