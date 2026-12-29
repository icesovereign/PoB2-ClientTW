# 版本與發布

首個正式版為 `v0.2.0`。專案使用獨立的三段數字版本，在根目錄的 `VERSION` 中記錄，不含 `v` 前綴。目前為 0.4.3，下一個修正版可用 0.4.4。遊戲和 PoB2 版本另外記錄。GitHub 標籤使用 `v` 前綴，已發布的版本號不可重用。發布後請確認正式版標為 Latest。

## 引導協定

`PoB2-ClientTW.exe` 僅供安裝、重裝與更新。請保持發行公鑰、倉庫、協定 1、元件檔名、安裝目錄結構與啟動參數穩定。一般更新只需要改動其他元件。引導程式的檔案版本獨立保留。使用者無需因發布新套件而重下載引導程式。更換金鑰或協定之前須規劃遷移。

從 v0.4.0 起，正式發行固定使用 `installer/bootstrap.lock.json` 記錄的引導器。一般版本只更新 `VERSION`。簽署建置會依次查找 build 快取、dist 和鎖定版本的 GitHub Release，再核對 SHA-256。請保留這個基準 Release。未簽署的開發建置仍會從原始碼編譯引導器。

1. 引導程式先嘗試使用本機已驗證的更新器。首次安裝只取 `releases/latest/download/update.json` 和清單對應版本的 `PoB2-ClientTW-Updater.exe`。簽名內容保留協定 1 的欄位，另加 `updater_api=1`。舊版仍能下載三個 EXE 並透過啟動器完成遷移。
2. 更新器檢查版本。若需更新自身，會在獨立目錄驗證下一版更新器，再啟動該程式接手。新版同時取得啟動器和安裝器，核對完整簽名清單和三個檔案，並在背景試啟動兩個元件。通過後才原子寫入 `tools/active.txt` 並保留 `tools/previous.txt`。失敗時不切換，版本較舊的清單無法取代已驗證的新版。
3. 安裝器管理選項、套件部署與修復，透過更新器的背景作業下載繁中套件和資料庫，選用 Python 並執行建置。程式版本仍由 `current.txt` 獨立管理。啟動器在無需檢查時直接啟動。配置器可離線使用。

若確實要更換引導器，先在隔離環境用新原始碼建置和測試，再把新檔放入 dist 並明確更新鎖定版本和雜湊。一般發行不需執行這一步。發布私鑰只留在發布者 Windows 使用者金鑰容器。

啟動器元件內含 Play、Config、Update 和 Gear 四個程式資源，分別安裝為 PoB2 啟動器.exe、PoB2 配置器.exe、PoB2 更新器.exe、PoB2 裝備助手.exe。裝備助手隨啟動器發行，無需額外上傳附件。配置器離線運作，在安裝快取中驗證原始字型。更新字體或基線邏輯時，請以 TW_QA_FONT 指向已驗證的原始 NotoSansCJKtc-Regular.otf，執行測試比對五檔輸出。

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

在測試副本的啟用版本下檢查 `report/checks.json`。除了 `ui-review.csv`、`calc-review.csv` 和 `unique-review.csv`，也要查看 `generated-review.csv`。這份報告會列出計算頁動態產生的屬性名稱、技能類型、物品詞綴、標籤與排序選單中的疑似英文。請對照原始欄位逐項判斷，保留品牌、檔名、快捷鍵及使用者自訂文字。`verify.py` 另會以測試戒指檢查抗性表格和 F9 切換，並開啟再關閉共用物品刪除提示，不執行刪除。

第一行使用引導程式，其他指令從安裝目錄驗證。--headless 不顯示視窗也不啟動 PoB2。未加 --apply 時只驗證路由及必要元件。--offline 可供已有快取的安裝使用。執行 --select-home 會變更此引導程式記住的目錄，請使用獨立測試副本。

```powershell
.\PoB2-ClientTW.exe --headless --select-home "D:\Tools\PoB2-ClientTW" --apply --database --track master --log "D:\Tools\install.log"
& "D:\Tools\PoB2-ClientTW\PoB2 配置器.exe" --headless --policy manual --font 115 --log "D:\Tools\config.log"
& "D:\Tools\PoB2-ClientTW\PoB2 啟動器.exe" --headless --log "D:\Tools\launch.log"
& "D:\Tools\PoB2-ClientTW\PoB2 更新器.exe" --headless --apply --log "D:\Tools\update.log"
```

背景部署腳本若需等待 WinForms 程式結束，請使用 `Start-Process -WindowStyle Hidden -Wait` 或 `subprocess.run`。測試完可用 `--policy ask` 恢復預設，`--policy auto` 對應自動安裝。
