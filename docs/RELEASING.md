# 版本與發布

首個正式版為 `v0.2.0`。專案使用獨立的三段數字版本，在根目錄的 `VERSION` 中記錄，不含 `v` 前綴。下一個修正版可用 `0.2.1`，功能改版可用 `0.3.0`。遊戲和 PoB2 版本另外記錄。GitHub 標籤使用 `v` 前綴，已發布的版本號不可重用。發布後請確認正式版標為 Latest。

## 引導協定

`PoB2-ClientTW.exe` 僅供安裝、重裝與更新。請保持發行公鑰、倉庫、協定 1、元件檔名、安裝目錄結構與啟動參數穩定。一般更新只需要改動其他元件。引導程式的檔案版本獨立保留。使用者無需因發布新套件而重下載引導程式。更換金鑰或協定之前須規劃遷移。

引導程式和安裝目錄內的啟動器、更新器透過 Router.cs 取得 `releases/latest/download/update.json` 並驗證簽名，僅從 `releases/download/v版本號/` 取得同一版的三個 EXE。每次下載到獨立資料夾，驗證三個檔案之後才更新 tools/active.txt。已安裝的新元件不會被舊清單降級。啟動器檢查目前啟用版本的標記及上游 Git 提交。安裝器和更新器依相同簽名清單，按需下載並快取 ZIP 或資料庫。簽名私鑰留在發布者 Windows 使用者金鑰容器。

啟動器元件內含 Play、Config、Update 三個程式資源，分別安裝為 PoB2 啟動器.exe、PoB2 配置器.exe、PoB2 更新器.exe。它們從自身目錄讀取元件清單，無需引導程式或 .path。配置器離線運作，在安裝快取中驗證原始字型。更新字體或基線邏輯時，請以 TW_QA_FONT 指向已驗證的原始 NotoSansCJKtc-Regular.otf，執行測試比對五檔輸出。

## 準備

在受信任的 Windows x64 電腦上使用 64 位元 Python 3.11 以上及 .NET Framework 4.8。一般開發者可執行 `py -3 build.py` 產生未簽署程式與精簡包。這個版本的引導程式預設只會使用已簽署的正式元件。

1. 更新遊戲，使用一份可信任的本機遊戲模式安裝重新建置，確認驗證報告。發布時會核對遊戲索引、規格與提取程式的雜湊。若提取程式已更動，可先用新原始碼產生精簡 ZIP，在獨立的測試安裝中更新 kit 及 cmd 檔，再執行 Update.cmd --reextract。
2. 更新 VERSION 與說明。使用已授權的發布帳戶執行下列指令。將路徑換成前述驗證成功的安裝目錄。
3. 查看 build/verify.log 和測試結果。請勿將 dist、build、遊戲封裝、個人設定、角色檔、測試快取或任何私鑰加入 Git。

```powershell
py -3 build.py --sign --data-home "D:\Tools\PoB2-ClientTW"
py -3 -m unittest discover -s tests -v
py -3 tools/release.py
```

可選資料庫在套用個人詞庫、後備翻譯與 PoB2 專屬配對之前產生。只匯出允許的詞條、匹配規則及索引識別碼。資料庫改動也需要新版本號與整套發行檔案。

## 建立 GitHub 正式版

先驗證安裝與更新流程，確認 Git 工作樹乾淨且 main 已推送到目標提交。準備 UTF-8 發布說明，安裝 GitHub CLI 並以有權限的帳戶登入。在倉庫根目錄依序執行。

```powershell
py -3 tools/release.py --draft build/release-notes.md
py -3 tools/release.py --publish
```

第一步建立草稿並回讀所有附件。確認後執行第二步，會重新檢查提交、簽名、附件與本機內容，再標為最新正式版。請確認匿名下載、引導器自動升級、無更新啟動、離線復用與移轉舊安裝。

| 正式附件 | 用途 |
| --- | --- |
| PoB2-ClientTW.exe | 一般使用者唯一需要下載的檔案 |
| PoB2-ClientTW-Launcher.exe | 判斷啟動、安裝及更新 |
| PoB2-ClientTW-Setup.exe | 首次安裝 |
| PoB2-ClientTW-Updater.exe | 更新、設定與回退 |
| PoB2-ClientTW-Lite.zip | 本機翻譯工具 |
| PoB2-ClientTW-Data.json.gz | 可選免客戶端資料庫 |
| update.json | 簽名清單 |

## 背景測試

第一行使用引導程式，其他指令從安裝目錄的三個入口驗證。--headless 不顯示視窗也不啟動 PoB2。未加 --apply 時只驗證路由及必要元件。--offline 可供已有快取的安裝使用。執行 --select-home 會變更此引導程式記住的目錄，請使用獨立測試副本。

```powershell
.\PoB2-ClientTW.exe --headless --select-home "D:\Tools\PoB2-ClientTW" --apply --database --track master --log "D:\Tools\install.log"
& "D:\Tools\PoB2-ClientTW\PoB2 配置器.exe" --headless --policy manual --font 115 --log "D:\Tools\config.log"
& "D:\Tools\PoB2-ClientTW\PoB2 啟動器.exe" --headless --log "D:\Tools\launch.log"
& "D:\Tools\PoB2-ClientTW\PoB2 更新器.exe" --headless --apply --log "D:\Tools\update.log"
```

背景部署腳本若需等待 WinForms 程式結束，請使用 `Start-Process -WindowStyle Hidden -Wait` 或 `subprocess.run`。測試完可用 `--policy ask` 恢復預設，`--policy auto` 對應自動安裝。
