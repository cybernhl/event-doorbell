# Custard terminal 研究整理 + 與 connectcmpbot_rust 差異／可參考之處

> 明文公開版，供目前開發 `cybernhl/connectcmpbot_rust` 的 agent 參考。
> 來源：`cybernhl/Custard` fork 快照 `fc24deed`（2026-03-23）的 `terminal/` module 唯讀研讀（未建置、未執行其程式碼或 .so）；`connectcmpbot_rust` 以 master `4867371`（2026-12-25）文件與原始碼對照。
> 授權警告先講：Custard 根目錄是 LGPLv3 +「特殊許可」（僅中國大陸免費，港澳台海南明文排除，大陸以外一千萬人民幣，衝突時以特殊許可為準）。**以下只供概念與架構參考，不要複製 Custard 的程式碼、二進位或 rootfs 資產進 connectcmpbot_rust。**

## 一、Custard terminal 是什麼（白話）

它不是單純的終端模擬器，而是「在 Android app 內塞入完整 Ubuntu + SSH/FTP/SSHD + Compose 終端 UI」的子系統，目的是讓 AI Agent 能在手機上跑 shell 工具。縫合來源：

1. **終端畫面**：概念借鑑 Termux `terminal-emulator`/`terminal-view`（Apache-2.0），但 Custard 沒直接搬，自己用 Kotlin/Compose Canvas 重寫 ANSI 模擬器（`AnsiTerminalEmulator`）。
2. **PTY 假終端**：借鑑 Termux/Android Terminal Emulator 的 JNI 概念（`createSubprocess` 等函式名），用 `forkpty` 重寫，多加 termios flags / FIONREAD 判斷「程式是否在等互動輸入」，給 AI 用。
3. **PRoot**（termux/proot，GPL-2.0-or-later）：不用 root、不用虛擬機，假裝 chroot/root 跑整套 Linux；編成 `libproot.so` 塞進 jniLibs。
4. **PRoot-Distro**（Termux 生態）：拿其 Ubuntu noble rootfs 包（`ubuntu-noble-aarch64-pd-v4.18.0.tar.xz`）、目錄佈局（`usr/var/lib/proot-distro/installed-rootfs/ubuntu`）與 `setup_fake_sysdata.sh`（檔頭自述 edited to fit PRoot-Distro，含 `(proot@termux)`），改成 app 內建、自己產生 `common.sh` 安裝/登入腳本；另有 `su` 真 chroot 模式。
5. **Ubuntu + Bash/BusyBox**：被跑的 Linux、命令直譯器、解包工具。
6. **遠端存取**：JSch 0.1.55（SSH/SFTP client）、Apache MINA SSHD 2.10.0（手機上開 SSH server）、Apache FTPServer 1.2.0（FTP 分享 rootfs）。
7. **CustardTerminal**（推論）：作者自己的獨立終端 app（`UpdateChecker` 指向 `kymjs/CustardTerminal`，現 404），後抽成 module。多 session、命令佇列、prompt 判斷、螢幕讀取等 AI 工具層在這一層。

縫合流程：BusyBox 解開 Ubuntu 包 → PRoot 假裝 root 把 Ubuntu 資料夾當根目錄（bind /dev /proc /sys /sdcard / app home）→ 裡面跑 Bash → 文字經 ANSI 模擬器畫到 Canvas → AI 工具層（app 的 `StandardTerminalCommandExecutor`，in-process 走 `TerminalManager`，不用其 AIDL service）送命令、收逐行輸出事件。

關鍵缺陷（讀碼確認）：

- 命令完成靠 shell prompt 正則啟發式判斷，**沒有 exit code**；工具層完成時 `exitCode` 恆為 0、逾時才 -1，`false` 也被當成功。
- 輸出 chunk 以空字串 join，逐行換行遺失；Flow 版先送命令才訂閱，有漏事件競態。
- 模擬器以 Kotlin `Char` 為一格，寬字元（CJK/emoji/combining）排版錯位；DCS、mouse reporting、bracketed paste 未實作。
- 6 個預編譯 `.so`（bash/busybox/proot/loader/libtalloc/sudo）與 Ubuntu rootfs 無版本、來源、建置腳本、checksum；僅 arm64-v8a；legacy JNI packaging。
- FTP 與本地 SSHD 預設密碼硬編碼在原始碼（值不引述）；預設中國鏡像源、resolv.conf 寫死 8.8.8.8、bind `/sdcard` 與 app home 進 guest。
- AIDL service `exported=false`，介面窄（只能對當前 session 送命令、無 stdin/resize/exit code），實際 app 不用它。

## 二、與 connectcmpbot_rust 的差異

| 面向 | Custard terminal | connectcmpbot_rust（master 4867371） |
|---|---|---|
| 定位 | Android-only，AI Agent 在手機本地跑 Ubuntu shell + 遠端存取 | CMP/KMP 跨平台（Android/Desktop/iOS）SSH client library + Compose UI，連遠端主機；無本地 Linux |
| 終端模擬器 | 自寫 Kotlin Canvas ANSI 模擬器，Char 格、寬字元弱、DCS/mouse/bracketed paste 缺 | Android 用真 termlib 0.4.0（libvterm）；Desktop/iOS vendored libvterm JNI/cinterop + Canvas cell snapshot，含 combining chars/scrollback。純 Kotlin VT 版已抽到 `kotlin-terminal` branch，主線不用 |
| SSH client | JSch 0.1.55（舊），密碼/公鑰、SFTP、forwarding、reverse tunnel | 可插拔雙引擎：russh（Rust，三平台、五 native target + iOS staticlib）+ cbssh/sshlib 0.6.15（22 項 capability）；capability 聯集、缺功能明確拋 `UnsupportedSshFeature`、簽名外包不持有私鑰、known-hosts 記錄 |
| SSH/FTP server | 有（Apache SSHD + FTPServer），但預設密碼硬編碼 | 無（client only） |
| 本地執行 | PRoot Ubuntu / su chroot、SAF DocumentsProvider 暴露 guest 檔案系統 | 無本地 shell / proot |
| Session/命令語意 | 多 session、逐 session 命令佇列、prompt 判斷完成、互動輸入偵測、全屏螢幕快照讀取（給 Agent） | byte-stream transport（不做 ANSI 解析/字串轉換），人類互動導向；無命令完成/exit 語意（cbssh 有 CHANNEL_EXEC，russh exec 尚未列 capability） |
| 平台/打包 | arm64-v8a only、預編譯 .so 來源不明、legacy packaging | native 可重現建置（zig/mingw 五 target）、JitPack 發布、CI smoke + required target 失敗必紅、產物實下載驗證 |
| 授權 | LGPLv3 + 特殊許可（排除港澳台），copyleft 二進位無 corresponding source | ConnectBot/termlib/russh 皆 Apache-2.0 |
| UI 周邊 | 虛擬鍵盤自訂、字型設定、setup/鏡像源設定、SSH 設定畫面 | Host 清單/編輯、profiles、pubkeys、known hosts、port forwards、color schemes |

一句話：兩者只有「Compose 終端 UI + SSH」表面重疊；Custard 是 Agent 本地執行環境，connectcmpbot_rust 是跨平台 SSH client 函式庫。connectcmpbot_rust 在模擬器正確性、SSH 引擎、打包可稽核性、授權上都明顯更健全，Custard 的自寫模擬器與預編譯資產不值得回頭參考。

## 三、可參考之處（概念層，依價值排序）

1. **本地 shell 作為一種 transport**：Custard 證明「app 內本地 Linux shell」有真實需求（Agent 工具執行）。connectcmpbot_rust 的 `CommunicationTransport` byte-stream 介面形狀剛好能容納一個 `LocalTransport`（Android forkpty / Desktop posix PTY），甚至可選的 proot-distro Ubuntu 模組。注意授權邊界：PRoot 是 GPL-2.0-or-later、rootfs 含大量 GPL 套件，必須做成**獨立可選 artifact**，不要污染 Apache-2.0 的 shared/shared-communication；資產要記錄版本 + checksum + corresponding source 取得方式（Custard 沒做，是反面教材）。
2. **Agent/exec 模式的介面設計**：若未來要讓程式（而非人類）用終端，Custard 的多 session、命令佇列、螢幕快照、互動等待偵測（PTY termios + FIONREAD）是現成需求清單；但完成判斷必須改掉——SSH exec channel 本身有 exit-status（cbssh 已有 CHANNEL_EXEC，russh 應補上），互動 shell 則用 sentinel marker + `$?` 回報，不要學 prompt 猜測與 exitCode 恆 0。
3. **SFTP/檔案介面形狀**：connectcmpbot_rust 目前 SFTP 介面尚無形狀（PLAN/HISTORY 自述）。Custard 用同一 `FileSystemProvider` 抽象統一本地 guest 與 SSH 遠端檔案，可參考其介面切法（不抄實作）；同理其 SAF DocumentsProvider 是 Android 上暴露檔案系統的一種做法。
4. **虛擬鍵盤/額外按鍵列與字型設定**：Custard 有虛擬鍵盤自訂對話框與字型管理，對手機 SSH UI 是實用參考；connectcmpbot_rust 的 IME/特殊鍵處理可對照其 control 序列對照表（enter/tab/esc/方向鍵/ctrl/alt/shift）檢查覆蓋率。
5. **反面教材清單**（不要學）：硬編碼預設憑證、FTP 明文分享、bind /sdcard 與 app home 進 guest、預設第三方鏡像與寫死 DNS、更新檢查打已消失的 repo、AIDL 介面與實際使用脫節、README 宣稱 standalone 但與宿主路徑/資產緊耦合。
6. **測試題材**：`false` 的 exit code、寬字元/emoji、bracketed paste、mouse、alternate screen、resize reflow——libvterm 路線本應全過，值得加回歸測試證明與 Custard 自寫版的差距。

## 四、結論

不要複製 Custard terminal 的任何程式碼或資產（授權 + 來源不明）。值得帶走的只有三個概念：本地 shell transport 的需求與介面位置、Agent exec 模式的需求清單（以 exit-status/sentinel 正確實作）、SFTP 統一檔案介面的切法。其餘面向 connectcmpbot_rust 現行路線（libvterm + russh/cbssh 可插拔 + 可重現 native 建置）都比 Custard 健全，維持即可。
