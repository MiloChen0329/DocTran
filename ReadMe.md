# DocTran

DocTran 是一個本機命令列轉換器，使用 MarkItDown、Pandoc 與 ezdxf 等現有工具處理文件，不會上傳輸入檔。

## 支援方向

| 來源 | 輸出 | 實作方式與限制 |
|---|---|---|
| PDF、DOCX、PPTX、XLSX | Markdown | MarkItDown；主要抽取文字與表格，不保留原始版面。 |
| Markdown | PDF、DOCX、PPTX | Pandoc；輸出 PDF 另外需要可用的 PDF engine，例如 LaTeX。 |
| Markdown | XLSX | 將 Markdown 表格寫入工作表。 |
| DXF | Markdown | 輸出支援圖元的結構化 `cad-json` 區塊。 |
| Markdown | DXF | 讀取 `cad-json` 區塊，支援 LINE、CIRCLE、ARC、TEXT、MTEXT、POINT。 |
| DWG | Markdown／DXF | 需自行安裝 LibreDWG 的 `dwg2dxf`。 |
| Markdown／DXF | DWG | 需自行安裝 LibreDWG 的 `dxf2dwg`；DWG 相容性依版本與圖元而異。 |

CAD 轉換不是無損格式轉換。DXF 匯出只保留 LINE、CIRCLE、ARC、TEXT、MTEXT、POINT；Markdown 的 `cad-json` 區塊支援 LINE、CIRCLE、ARC、TEXT、MTEXT、POINT。圖塊、尺寸、約束、3D 實體及完整版面資訊不在支援範圍內。

## 安裝

需要 Python 3.10 或更新版本。於 Windows PowerShell 執行：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

Markdown 輸出 PDF、DOCX、PPTX 需要 Pandoc。可從 [Pandoc 安裝頁](https://pandoc.org/installing.html) 安裝，並確認 `pandoc --version` 可執行。DWG 支援需另外安裝包含 `dwg2dxf` 和 `dxf2dwg` 的 LibreDWG 版本，且將程式加入 `PATH`。

## 使用

```powershell
python -m doctran input.pdf -o output.md
python -m doctran notes.md -o notes.docx
python -m doctran tables.md -o tables.xlsx
python -m doctran drawing.dxf -o drawing.md
python -m doctran drawing.md -o drawing.dxf
python -m doctran drawing.dxf -o drawing.dwg
python -m doctran drawing.dwg -o drawing.dxf
```

也可以使用不依賴 `doctran` 套件原始碼的單檔版本：

```powershell
python -m pip install "markitdown[pdf,docx,pptx,xlsx]>=0.1.0" "ezdxf>=1.4" "openpyxl>=3.1"
python doctran_standalone.py input.pdf -o output.md
python doctran_standalone.py notes.md -o notes.docx
```

單檔版本不需安裝 DocTran 套件本身，但仍需安裝上列 Python 轉換依賴；Pandoc、PDF engine 與 LibreDWG 仍是選用的外部工具。

執行 `python -m doctran --help` 查看參數。輸出格式由 `-o` 指定的副檔名決定。

## 開發與驗證

```powershell
python -m unittest discover -s tests
python -m compileall -q doctran
```

## 編譯 Windows GUI 執行檔

此建置會產生 `dist\DocTran\DocTran.exe`，並將 Python 與 Python 相依套件放入同一個目錄：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\build_exe.ps1
```

散佈時必須保留 `dist\DocTran` 整個資料夾，不可只複製 `DocTran.exe`。介面不會自動安裝 Pandoc、PDF engine 或 LibreDWG；使用對應格式時仍須安裝並加入 `PATH`。

## 動態設定

GUI 的「設定…」視窗與命令列共用使用者設定檔 `settings.json`。Windows 預設位於 `%APPDATA%\DocTran\settings.json`；每次轉換會重新讀取，不需要重新編譯。

可設定 Pandoc、LibreDWG 工具路徑、PDF engine、預設輸入／輸出目錄、Markdown 編碼與最近輸入目錄記憶：

```powershell
python -m doctran --settings-path
python -m doctran --settings
python -m doctran --set "tools.pandoc=C:\Tools\pandoc.exe"
python -m doctran --set "tools.pdf_engine=xelatex"
python -m doctran --set "conversion.default_output_directory=C:\Converted"
python -m doctran --reset-settings
```

工具路徑未設定時會沿用 `PATH`；PDF engine 未設定時由 Pandoc 自動選擇。

