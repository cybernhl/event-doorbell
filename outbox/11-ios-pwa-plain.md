## iPhone 也可以把 Muse 裝成像 App 一樣（PWA「加入主畫面」）

不用去 App Store 下載，iOS 本身就有這個模式，叫「加入主畫面」的網頁 App（PWA）：

1. 用 **Safari** 開 [muse.ai](https://muse.ai)，登入
2. 點**分享按鈕**（方框加箭頭那個）
3. 選**「加入主畫面」**
4. 確認「打開為網頁 App」是開啟，按**加入**

之後桌面就有 Muse 圖示，點開是全螢幕獨立視窗、沒有網址列，跟 App 幾乎一樣。第一次從圖示打開可能要再登入一次，正常現象（它的儲存空間跟 Safari 分開）。

**好處**
- 不用更新，永遠是最新版網頁
- 不受 App Store 地區／裝置限制

**跟 Android 的差別**
- Safari **不會自動跳安裝提示**，要自己手動走分享選單（Android Chrome 會自己彈「要不要安裝」）
- Android 是 Chrome 產生一個 WebAPK 套件；iOS 只是主畫面圖示＋獨立視窗，不是真的安裝包
- 通知有條件：iOS 16.4 起主畫面網頁 App 支援 Web Push，要先加入主畫面、從圖示打開、再點按鈕允許；桌面小工具、HealthKit 配對這類還是原生 App 才有

聊天、派工這類日常使用，網頁版完全夠用。

---
背景：Android 手機因 Play 安全防護認證未通過，Google Play 不給裝 Muse 原生版，改用 muse.ai 網頁版、Chrome 安裝為 WebAPK 後正常使用；由此確認 iOS 也有對應模式，整理如上。
