# DocTran Function Specification

## 1. 文件資訊

- 產品：DocTran
- 文件類型：功能規格
- 適用介面：本機命令列
- 狀態：依目前程式實作整理

## 2. 目的與範圍

DocTran 以輸入檔與輸出檔的副檔名選擇轉換流程，提供常見 Office/PDF 文件、Markdown、DXF 與可選 DWG 工具鏈之間的轉換。程式處理本機檔案，不提供伺服器、圖形介面、批次佇列或檔案上傳功能。

轉換結果不保證保留原始文件的完整版面或 CAD 語意。實際支援範圍如下表；表中標示外部工具的功能，只有在工具已安裝且可由 `PATH` 找到時才能使用。

## 3. 支援的轉換

| 輸入 | 輸出 | 處理方式與條件 |
|---|---|---|
| PDF、DOCX、PPTX、XLSX | Markdown | 使用 MarkItDown 抽取文字與表格；不保留原始版面。 |
| Markdown | PDF、DOCX、PPTX | 呼叫 Pandoc。PDF 另需 Pandoc 可用的 PDF engine，例如 LaTeX。 |
| Markdown | XLSX | 將 Markdown pipe table 寫入各自的工作表。 |
| DXF | Markdown | 由 DXF modelspace 抽取支援圖元，寫入 `cad-json` 程式碼區塊。 |
| Markdown | DXF | 讀取第一個 `cad-json` 區塊並建立 DXF modelspace。 |
| DWG | Markdown、DXF | 先以 LibreDWG `dwg2dxf` 轉成暫存 DXF，再依目標格式轉換。 |
| Markdown、DXF | DWG | 以 LibreDWG `dxf2dwg` 輸出；Markdown 會先轉成暫存 DXF。 |

不在此表的來源/目標格式組合皆回報不支援。副檔名不區分大小寫；目標格式由輸出路徑副檔名決定。

## 4. 命令列介面

### 4.1 語法

```text
python -m doctran INPUT -o OUTPUT
```

安裝套件後也可使用：

```text
doctran INPUT --output OUTPUT
```

- `INPUT`：必填的來源檔案路徑。
- `-o`、`--output`：必填的目標檔案路徑。
- `-h`、`--help`：顯示命令列說明。

### 4.2 路徑處理

1. 來源必須存在且為檔案。
2. 來源與目標解析後不得為同一路徑。
3. 目標的父目錄不存在時會自動建立。
4. 若目標檔案已存在，轉換器或檔案輸出流程可能覆寫該檔案；使用者應先確認目標路徑。

## 5. 文件轉換規格

### 5.1 PDF、DOCX、PPTX、XLSX 轉 Markdown

- 由 MarkItDown 處理來源並將抽取文字寫入 UTF-8 Markdown 檔案。
- 版面、字型、分頁、試算表公式/格式及投影片視覺配置不保證保留。
- 此路徑不要求 Pandoc。

### 5.2 Markdown 轉 PDF、DOCX、PPTX

- 呼叫 `pandoc INPUT -o OUTPUT`。
- DOCX/PPTX 需使用 Pandoc 支援的文件轉換能力。
- PDF 輸出需額外配置 PDF engine；Pandoc 不存在或執行失敗時，命令以錯誤結束。

### 5.3 Markdown 轉 XLSX

- 偵測 pipe-delimited Markdown 表格；分隔列的每個儲存格須符合至少三個連字號，前後可有對齊冒號與空白。
- 每一個表格建立一張工作表，名稱依序為 `Table 1`、`Table 2` 等。
- 儲存格內容按文字寫入；第一列作為表頭使用，並設定凍結窗格 `A2` 與自動篩選範圍。
- 支援反斜線跳脫的 pipe 字元。沒有偵測到表格時回報錯誤。
- 不轉換 Markdown 表格以外的正文、公式或樣式。

## 6. CAD 轉換規格

### 6.1 DXF 轉 Markdown

- 只讀取 DXF 的 modelspace。
- 對每個支援圖元輸出圖元類型與圖層；不支援的圖元會略過。
- Markdown 包含來源圖名、支援圖元數量，以及 JSON 格式的 `cad-json` fenced code block。
- 支援圖元與輸出欄位：

| 圖元 | 欄位 |
|---|---|
| LINE | `start`、`end` |
| CIRCLE | `center`、`radius` |
| ARC | `center`、`radius`、`start_angle`、`end_angle` |
| TEXT | `text`、`insert` |
| MTEXT | `text`、`insert` |
| POINT | `location` |

欄位座標取自 DXF/ezdxf；座標值序列可包含 Z 值。此流程不輸出圖塊、尺寸、約束、3D 實體或完整版面資訊。

### 6.2 Markdown 轉 DXF

- 來源必須含有第一個以 ```` ```cad-json ```` 開始的程式碼區塊；該區塊必須是合法 JSON 物件，並含有 `entities` 陣列。
- 每個陣列項目必須是物件，且 `type` 為 `LINE`、`CIRCLE`、`ARC`、`TEXT`、`MTEXT` 或 `POINT`，大小寫不拘。
- `layer` 為可選字串，省略時使用圖層 `0`；指定但尚不存在的圖層會建立。
- 各圖元必填資料如下：

| 圖元 | 必填欄位 |
|---|---|
| LINE | `start`、`end` |
| CIRCLE | `center`、`radius` |
| ARC | `center`、`radius`、`start_angle`、`end_angle` |
| TEXT | `text`、`insert` |
| MTEXT | `text`、`insert` |
| POINT | `location` |

範例：

````markdown
```cad-json
{
  "entities": [
    {
      "type": "LINE",
      "layer": "0",
      "start": [0, 0, 0],
      "end": [100, 50, 0]
    }
  ]
}
```
````

Markdown 內其他文字不會轉成 CAD 圖元。此轉換只生成對應的 DXF modelspace 圖元，不重建來源 CAD 的完整文件結構。

### 6.3 DWG 互轉

- DWG 輸入必須能由 `dwg2dxf` 轉成暫存 DXF；目前 DWG 可輸出 Markdown 或 DXF。
- DWG 輸出來源限 DXF 或 Markdown；必須能由 `dxf2dwg` 處理中間 DXF。
- 暫存 DXF 在單次轉換結束後刪除。
- LibreDWG 版本及其 DWG 版本、圖元支援度可能不同；不保證無損或跨版本相容。

## 7. 依賴與執行環境

- Python 3.10 或更新版本。
- 專案 Python 相依套件：`ezdxf`、`openpyxl`、`markitdown` 及 PDF/DOCX/PPTX/XLSX extras；以 `pyproject.toml` 宣告版本需求為準。
- `doctran_standalone.py` 可直接執行，不需安裝或匯入 DocTran 套件模組；仍須用 pip 安裝上述 Python 相依套件。
- Markdown 輸出 PDF、DOCX 或 PPTX：需安裝 Pandoc 並確保 `pandoc` 位於 `PATH`；PDF 另需 PDF engine。
- DWG 轉換：需安裝提供 `dwg2dxf`、`dxf2dwg` 的 LibreDWG，並確保兩個命令位於 `PATH`。

單檔版本的 Python 相依套件安裝命令：

```powershell
python -m pip install "markitdown[pdf,docx,pptx,xlsx]>=0.1.0" "ezdxf>=1.4" "openpyxl>=3.1"
```

基本安裝：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

## 8. 錯誤處理與結束狀態

- 缺少來源檔、輸入輸出路徑相同、未支援的格式組合、缺少外部命令、無效 `cad-json` 或 Markdown 中沒有表格時，轉換不應視為成功。
- 已識別的轉換錯誤、作業系統錯誤與子程序錯誤會以 `doctran:` 前綴輸出至標準錯誤，並以狀態碼 `1` 結束。
- 命令列參數錯誤由 argparse 處理；`--help` 正常結束。
- 第三方函式庫的解析錯誤可能依該函式庫的例外型別呈現；不保證所有外部錯誤都轉成一致的 DocTran 訊息。

## 9. 非功能需求與限制

- 轉換由本機程式和外部命令執行；DocTran 本身不提供上傳、帳號或網路服務功能。第三方套件自身的行為不在此保證範圍內。
- 不承諾文件轉換的版面保真，也不承諾 CAD 轉換的無損性。
- 不支援批次模式、stdin/stdout 串流、圖形介面、CAD 圖塊/尺寸/約束/3D 實體重建，亦不自動安裝 Pandoc、PDF engine 或 LibreDWG。
- 外部命令以參數陣列呼叫，不透過 shell 組合命令字串。

## 10. 驗收條件

1. `python -m doctran --help` 顯示輸入路徑與必填輸出路徑。
2. 有效的 PDF、DOCX、PPTX、XLSX 可在 MarkItDown 依賴可用時轉為 Markdown。
3. Markdown 可在 Pandoc 可用時輸出 PDF、DOCX、PPTX；PDF engine 缺失時顯示轉換失敗。
4. 含一個或多個 pipe table 的 Markdown 可輸出 XLSX，各表格位於獨立工作表。
5. DXF 與 Markdown 的 `cad-json` 可往返保留六種列出的基本圖元與其支援欄位。
6. DWG 路徑在對應 LibreDWG 命令可用時執行；命令缺失或轉換失敗時回報錯誤。
7. 缺少來源檔、輸入輸出相同、無效 CAD JSON、無表格與未支援格式組合均不得回報成功。
8. 專案單元測試與 Python 編譯檢查通過。