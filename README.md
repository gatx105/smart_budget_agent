# 智慧記帳與預算管理 Agent

智慧記帳與預算管理 Agent 是一個以純 Python 開發的自然語言記帳工具。使用者可以透過文字描述多筆消費、設定預算或查詢歷史資料；Agent 使用可下載的 Qwen3 開放權重模型，在本機 Ollama 服務解析需求並呼叫 Python Tools，資料儲存在 SQLite。

## 主要功能

- 接收單筆或多筆口語化消費，例如「早上咖啡 50、搭捷運 25」
- 使用 Ollama 本機執行 Qwen3 8B（Q4_K_M）解析品項、金額、分類與消費日期
- 限制消費分類為固定標準類別，並將常見簡繁與同義分類正規化
- 透過 `record_expenses` 批次 Tool 將消費寫入 SQLite，並在消費觸及預算警戒線時主動提醒
- 設定／查詢分類預算，警戒線預設為預算的 85%
- 依日期區間查詢消費明細、總額與分類統計
- 在單一 Agent 執行期間保留最近 5 輪對話上下文
- 金額為零、負數、非整數或必要欄位缺漏時拒絕寫入並要求補充
- 提供手動 SQLite 檢查工具
- 支援透過 `.env` 設定本機 Ollama endpoint 與模型

目前執行範例：

```text
你：今天午餐花了 120 元
Agent：已記錄：午餐，120 元。（編號：1）
```

## 專案結構

```text
smart_budget_agent/
├── agent/
│   ├── core.py          # Agent 主流程
│   ├── llm_client.py    # OpenAI-compatible HTTP Client
│   ├── prompt.py        # System Prompt
│   └── tool.py          # Tool Registry 與 6 個 Tool Schema
├── database/
│   ├── db_setup.py      # SQLite 連線與資料表初始化
│   ├── repository.py    # 資料庫存取函式
│   └── smart_budget.db  # 執行後產生的本機資料庫
├── tools/
│   ├── expense_tools.py # 記帳、消費查詢與統計 Tools
│   ├── budget_tools.py  # 預算設定與檢查 Tools
│   └── validation.py    # 日期與期間驗證
├── evaluation/
│   └── run_evaluation.py  # 本機模型解析評估程式
├── tests/
│   ├── data/
│   │   └── expense_cases.json # 15 個自然語言評估案例
│   ├── test_agent.py
│   ├── test_budget_tools.py
│   ├── test_db_setup.py
│   ├── test_evaluation_dataset.py
│   ├── test_evaluation_runner.py
│   ├── test_expense_tools.py
│   ├── test_llm_client.py
│   └── test_repository.py
├── check_sql.py         # 手動 SQLite 檢查程式
├── main.py              # 命令列入口
├── Containerfile        # Podman 容器建置
├── requirements.txt
├── .env.example
└── README.md
```

## 執行環境

- Python 3.10 以上
- Ollama（本機模型服務）
- 首次下載模型時需要網路連線
- 建議至少 16 GB 系統記憶體；Qwen3 8B 模型檔約 5.2 GB，執行時還需額外記憶體
- SQLite，不需要另外安裝資料庫伺服器

## 安裝方式

進入專案目錄：

```powershell
cd D:\NTPU\Y4S1\AI_agent\phase1\smart_budget_agent
```

安裝相依套件：

```powershell
python -m pip install -r requirements.txt
```

安裝並啟動最新版本的 [Ollama](https://ollama.com/download)，下載 Qwen3 8B 模型：

```powershell
ollama pull qwen3:8b
```

此模型約 5.2 GB，採 Q4_K_M 量化，模型權重使用 Apache License 2.0。首次下載需要網路；下載完成後，推論在本機 Ollama 執行，不需要 OpenAI API Key。
執行 Agent 時，Ollama 服務必須保持啟動。Windows 上若 Ollama 桌面程式沒有自動啟動服務，可在另一個 PowerShell 視窗執行 `ollama serve`。
AMD GPU 是否能加速推論取決於顯示卡型號、驅動與 Ollama 版本；不支援時仍可用 CPU 執行，但速度會較慢。

複製環境設定範本：

```powershell
Copy-Item .env.example .env
```

編輯 `.env`：

```dotenv
LLM_API_KEY=ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen3:8b
```

`LLM_API_KEY=ollama` 是 Ollama OpenAI-compatible endpoint 所需的佔位值，不是秘密金鑰。若不使用 `.env`，也可以在目前 PowerShell 工作階段設定：

```powershell
$env:LLM_API_KEY = "ollama"
$env:LLM_BASE_URL = "http://localhost:11434/v1"
$env:LLM_MODEL = "qwen3:8b"
```

`.env` 已加入 `.gitignore`。本機模型權重由 Ollama 管理，不會提交至 GitHub。

若 8B 推論速度不理想，可將 `.env` 的 `LLM_MODEL` 改為 `qwen3:4b`，並確認已下載該模型：

```powershell
ollama pull qwen3:4b
```

## 啟動 Agent

```powershell
python main.py
```

輸入 `exit` 可離開程式。

建議測試：

```text
今天午餐花了 120 元
剛剛搭捷運花了 25
下午買咖啡 65 元
我今天買了一些東西
零元測試
exit
```

Agent 預期會：

- 正常消費：執行 `record_expenses` 並寫入 SQLite
- 缺少金額：要求使用者補充金額
- 缺少品項或分類：要求使用者補充必要資訊
- 金額小於或等於零：拒絕寫入

## Tools

目前提供以下 Tools：

| Tool | 參數 | 說明 |
|---|---|---|
| `record_expense` | `item`, `amount`, `category`, `expense_date`, `note` | 記錄一筆消費 |
| `record_expenses` | `expenses`（每筆含 `item`, `amount`, `category`, `expense_date`, `note`） | 一次批次記錄所有消費；單筆輸入也放入一筆陣列項目 |
| `set_budget` | `category`, `amount`, `period_start`, `period_end` | 建立或更新分類期間預算 |
| `check_budget` | `period_start`, `period_end`, `category`（選填） | 查詢分類預算；省略分類則查詢整體預算 |
| `query_expenses` | `period_start`, `period_end`, `category`, `limit` | 查詢日期區間明細，分類及筆數上限選填 |
| `get_expense_summary` | `period_start`, `period_end`, `category` | 查詢總額及分類小計 |

日期採 `YYYY-MM-DD` 且起訖日皆包含；本週以週一至週日、本月以該月第一日至最後一日計算。相同分類、相同日期區間的預算設定會更新原預算；消費支出達到預算 85% 時顯示提醒，超出時顯示超支警告。金額欄位必須是整數；消費金額大於零，預算金額可為零。

消費與分類查詢只能使用「餐飲、交通、購物、日用品、娛樂、學習、醫療、居住、其他」。書籍、電子產品及一般商品歸為「購物」；常見簡繁或同義分類會正規化至標準名稱，清單外分類會拒絕寫入。

執行流程：

```text
自然語言輸入
    ↓
LLM 解析參數
    ↓
產生 record_expenses Tool Call
    ↓
Python 驗證參數
    ↓
寫入 SQLite expenses 資料表
    ↓
回傳結構化執行結果
    ↓
顯示繁體中文確認訊息
```

## SQLite 資料庫

預設資料庫位置：

```text
database/smart_budget.db
```

第一次啟動或呼叫資料庫函式時，程式會建立 `expenses` 與 `budgets` 資料表。`expenses` 結構如下：

```sql
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    category TEXT NOT NULL,
    expense_date TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

`budgets` 以分類、開始日期及結束日期識別一組預算。查詢單一分類時，`check_budget` 需提供與設定時完全相同的分類及日期區間；省略分類時，會將該期間所有分類預算額加總，並與所有分類的實際支出比較。若該期間設定了「總預算」，整體查詢會優先採用該額度。記帳時會檢查所有包含該筆消費日期的分類預算，並在接近警戒線時檢查整體預算。

## 手動檢查 SQLite

執行：

```powershell
python check_sql.py
```

功能包括：

1. 列出資料表
2. 查看指定資料表欄位與前 100 筆資料
3. 執行唯讀 SQL 查詢
4. 離開程式

SQL 查詢模式只允許：

```sql
SELECT
WITH
PRAGMA
```

常用查詢：

```sql
SELECT * FROM expenses ORDER BY id;
SELECT category, SUM(amount) AS total FROM expenses GROUP BY category;
SELECT COUNT(*) AS count FROM expenses;
```

## 重置測試資料

刪除目前 SQLite 資料庫後重新啟動：

```powershell
Remove-Item database\smart_budget.db
python main.py
```

程式會建立全新的空資料庫。不要刪除 `.env`。

## 執行測試

```powershell
python -m unittest discover -s tests -q
python -m compileall -q agent database tools evaluation tests main.py models.py check_sql.py
```

測試涵蓋：

- SQLite schema、預算 upsert、明細與分類統計
- Ollama OpenAI-compatible Tool Call arguments 解析
- 單筆／多筆 Tool 整合、短期對話記憶
- 日期、金額、預算警戒線與錯誤輸入驗證
- Ollama 本機 endpoint 與 Qwen3 預設模型設定
- 15 個評估案例的格式與範圍

### 執行本機模型評估

確認 Ollama 已啟動且 `.env` 指定的模型已下載，再執行：

```powershell
python -m evaluation.run_evaluation --output before.json
```

程式會逐一送出 15 個案例，不會寫入正式 SQLite 資料庫，並輸出整體指標及逐案例的預期／實際參數，方便定位解析錯誤。指標包含參數／案例準確度、Tool 參數驗證成功率、預算邏輯正確率、錯誤數與平均延遲。若要比較改進前後結果，使用相同模型與案例集執行：

```powershell
python -m evaluation.run_evaluation --baseline before.json --output after.json
```

輸出中的 `comparison` 會列出各指標的基準值、目前值與差異。模型輸出可能因 Ollama 版本或模型設定略有不同。

## Podman 容器執行

本專案使用 Podman 建置及執行；`Containerfile` 是 Podman 預設建置檔名。容器只包裝 Python Agent，Ollama 與模型仍在主機執行。Windows 首次使用時初始化並啟動 Podman machine：

```powershell
podman machine init
podman machine start
```

確認主機上的 Ollama 服務及模型可用，並將 `.env.example` 複製為 `.env` 後，再建置映像：

```powershell
podman build -t smart-budget-agent .
```

### 讓容器連接 Windows 上的 Ollama

Podman machine 使用 WSL 網路時，先查看 machine 的 Windows 主機閘道與 WSL 子網：

```powershell
podman machine ssh 'ip -4 addr show eth0; ip -4 route'
```

將輸出中的 `default via` 位址作為 `$wslGateway`，並將 `eth0` 的網段作為 `$wslSubnet`。例如本次驗證環境為 `192.168.192.1` 與 `192.168.192.0/20`。在**系統管理員 PowerShell** 中建立只允許該 WSL 子網連到 Ollama 埠的防火牆規則：

```powershell
$wslGateway = "192.168.192.1"
$wslSubnet = "192.168.192.0/20"
New-NetFirewallRule `
  -DisplayName "Ollama from Podman WSL" `
  -Direction Inbound -Action Allow -Protocol TCP `
  -LocalAddress $wslGateway -LocalPort 11434 `
  -RemoteAddress $wslSubnet -Profile Any
```

在一般 PowerShell 中（將 `$wslGateway` 設為與前面相同的位址），設定 Ollama 只監聽 WSL 主機閘道：

```powershell
$wslGateway = "192.168.192.1"
[Environment]::SetEnvironmentVariable("OLLAMA_HOST", "$($wslGateway):11434", "User")
```

完全結束 Ollama（包含系統匣程式）後重新啟動，讓新設定生效。

容器中的 `host.containers.internal` 在本次 Windows/Podman 環境解析為 `169.254.1.2`，不是 Ollama 綁定的 WSL 閘道，因此執行容器時將 `LLM_BASE_URL` 指向 `$wslGateway`。以具名 volume 保存 SQLite 資料；`:U` 讓 Podman 將 volume 權限調整為容器內的非 root 使用者：

```powershell
podman run --rm -it `
  --env-file .env `
  -e LLM_BASE_URL=http://192.168.192.1:11434/v1 `
  -v smart-budget-data:/app/database:U `
  smart-budget-agent
```

若 WSL 閘道位址不同，請同步替換 `$wslGateway` 與容器的 `LLM_BASE_URL`；若網段變更，也要更新防火牆規則。`--rm` 只移除停止後的容器，不會刪除 `smart-budget-data` volume；資料會在重新建立容器後保留。模型權重不會複製到容器。

## 專案完成狀態

目前已完成：

- Agent 主流程與本機 Ollama Tool Calling
- 單筆及多筆消費記錄（批次 Tool 內逐筆執行 `record_expense`）
- 預算設定、餘額計算及消費後主動預警
- 消費明細查詢、期間摘要與分類統計
- 短期對話 Memory、日期／金額驗證與錯誤處理
- 測試資料集與本機模型評估工具
- `.env` 設定、SQLite 檢查工具與 Podman/Containerfile 建置方式
- 使用 Apache License 2.0 的可下載模型權重

已在 Windows/Podman WSL 環境驗證容器可呼叫主機 Ollama 的 OpenAI-compatible Chat Completions API；其他環境需依其 Podman machine 網路設定調整閘道與防火牆。

## 安全注意事項

- 本專案預設使用本機推論，不需要 OpenAI API Key
- 不要把 `.env` 加入 ZIP、PDF 或截圖
- `.env.example` 只保留非機密的本機設定值
- SQLite 資料庫屬於執行時產生的本機資料，不應混入公開測試資料
- Qwen3 模型權重採 Apache License 2.0；提交時應保留模型來源及授權資訊
