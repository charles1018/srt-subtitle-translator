# SRT Subtitle Translator

[![Python Version](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-957%20passed-brightgreen.svg)](tests/)
[![Coverage](https://img.shields.io/badge/coverage-htmlcov-lightgrey.svg)](htmlcov/)

將日文、英文等字幕翻成繁體中文，可使用本機 llama.cpp、OpenAI 或 Google Gemini。提供 Rust 桌面版、命令列版和 [Python 原始碼安裝方式](#python-install)。

<a id="release-install"></a>
## 下載與安裝 GitHub Releases 版本

**[下載最新正式版](https://github.com/charles1018/srt-subtitle-translator/releases/latest)** · [查看 0.1.3 更新內容](https://github.com/charles1018/srt-subtitle-translator/releases/tag/rust-v0.1.3)

第一次使用建議下載桌面版（GUI）。展開發佈頁底部的 **Assets**，依作業系統選一個檔案即可。以下以 0.1.3 為例，兩種版本都不需要安裝 Python、Rust 或 uv。

| 系統 | 桌面版（GUI） | 命令列版（CLI） |
|---|---|---|
| Windows x64 | `srt-translator-gui_0.1.3_x64-setup.exe` | `srt-translator-rs-0.1.3-x86_64-pc-windows-msvc.zip` |
| Linux x86_64 | `srt-translator-gui_0.1.3_amd64.deb` 或 `srt-translator-gui_0.1.3_x86_64.AppImage` | `srt-translator-rs-0.1.3-x86_64-unknown-linux-gnu.tar.gz` |

`Source code` 是原始碼。`.sha256` 是校驗檔，若要驗證下載內容，請一併下載同名校驗檔。Windows 可在 PowerShell 用 `Get-FileHash .\檔名 -Algorithm SHA256` 比對，Linux 可在下載目錄執行 `sha256sum -c 檔名.sha256`。

### 安裝桌面版

- **Windows**：按兩下 `srt-translator-gui_0.1.3_x64-setup.exe`，依指示完成後，從開始功能表開啟 **SRT Subtitle Translator**。
- **Ubuntu 22.04 以上**：在下載目錄開啟終端機，執行下列指令，再從應用程式選單啟動。

  ```bash
  sudo apt install ./srt-translator-gui_0.1.3_amd64.deb
  ```

- **Linux AppImage**：免安裝。在下載目錄授予執行權限後啟動。

  ```bash
  chmod +x srt-translator-gui_0.1.3_x86_64.AppImage
  ./srt-translator-gui_0.1.3_x86_64.AppImage
  ```

### 選擇翻譯服務

| 服務 | 啟動前準備 | 0.1.3 推薦模型 |
|---|---|---|
| OpenAI | 設定 `OPENAI_API_KEY` | `gpt-6-luna` |
| Google Gemini | 設定 `GOOGLE_API_KEY` 或 `GEMINI_API_KEY` | `gemini-3.5-flash-lite` |
| 本機 llama.cpp | 依[安裝指南](docs/llamacpp-setup-guide.md)啟動 `llama-server`，預設連線到 `http://localhost:8080` | `Hy-MT2-7B-Q4_K_M` |

雲端服務會將字幕內容送至所選供應商，並可能產生費用。只需設定所選服務的金鑰。本機模式不需要雲端金鑰，下載檔未包含模型或伺服器。

雲端金鑰可設為環境變數，或在下列目錄建立名為 `.env` 的純文字檔，填入例如 `OPENAI_API_KEY=你的金鑰`。請確認檔名沒有多出 `.txt`，儲存後重新啟動程式。

- Windows 桌面版預設使用 `%APPDATA%\srt-subtitle-translator\`，可貼到檔案總管網址列。
- Linux 桌面版預設使用 `~/.local/share/srt-subtitle-translator/`。若設定了 `XDG_DATA_HOME`，請改用該目錄下的 `srt-subtitle-translator/`。
- 桌面版若從已有 `config/` 的目錄啟動，會優先使用該目錄，其次才檢查執行檔旁的 `config/`。請將 `.env` 與 `config/` 並排放置。
- CLI 讀取執行指令時所在目錄的 `.env`。請勿上傳或分享含金鑰的檔案。

### 用桌面版翻譯第一個檔案

1. 按「選擇檔案」或將 `movie.srt` 拖進視窗。
2. 選擇來源語言和目標語言，例如英文 → 繁體中文。
3. 在「LLM 類型」選擇已準備好的服務，確認「模型」後選擇「僅顯示翻譯」或「雙語對照」。
4. 按「開始翻譯」。完成後查看訊息中的儲存路徑。預設會在原檔旁產生 `movie_繁體中文.srt`。

### 使用免安裝命令列版

Windows 請先完整解壓縮 ZIP，在含有 `srt-translator-rs.exe` 的資料夾開啟 PowerShell。以下範例使用 OpenAI，請把 `movie.srt` 放在同一資料夾。

```powershell
.\srt-translator-rs.exe version
.\srt-translator-rs.exe translate .\movie.srt -s 英文 -t 繁體中文 -p openai -o .\out
```

Linux 請在下載目錄解壓縮，進入執行檔所在目錄後放入字幕和所需的 `.env`。

```bash
tar -xzf srt-translator-rs-0.1.3-x86_64-unknown-linux-gnu.tar.gz
cd srt-translator-rs-0.1.3-x86_64-unknown-linux-gnu
./srt-translator-rs version
./srt-translator-rs translate movie.srt -s 英文 -t 繁體中文 -p openai -o ./out
```

翻譯結果在 `out/`，目錄不存在時會自動建立。使用 Google 時將 `-p openai` 改為 `-p google`，使用本機模型則改為 `-p llamacpp -m Hy-MT2-7B-Q4_K_M`。可用 `translate --help` 查看其他選項。

## ✨ Python 版功能特點

### 核心功能
- 🌍 **多語言支援**：支援日文、英文、韓文、法文、德文、西班牙文、俄文、繁體中文等語言
- 🤖 **多引擎支援**：
  - 實際翻譯 runtime：llama.cpp、OpenAI、Google
  - CLI provider 參數：llama.cpp、OpenAI、Google
  - GUI provider 下拉 / 模型發現：llama.cpp、OpenAI、Google
- 📝 **多格式支援**：SRT、VTT、ASS/SSA 字幕格式

### 進階功能
- 🖥️ **CLI 命令列模式**：支援命令列翻譯、批次處理、術語表管理、提示詞管理
- 📚 **術語表管理**：確保專有名詞翻譯一致性（支援建立、啟用/停用、JSON/CSV/TXT 匯入匯出）
- ⚡ **批量處理**：同時處理多個字幕檔案
- 🔄 **並發翻譯**：可調整並發數，優化翻譯效率；llama.cpp 會依 `llama-server --parallel` 實際 slots 自動收斂，Qwen3.5 家族模型則會依模型特性自動降至安全並發數
- 🆕 **結構-文本分離批次翻譯**：將字幕結構（timestamp/index）與文本分離，多句合併單一 API 請求翻譯後重組（1:1 行數驗證 + 自動退回逐句），大幅降低 token 消耗並消除 LLM 損壞結構的風險；CLI 用 `--structure-text`，GUI 勾選「批次翻譯」
- 💾 **翻譯快取**：自動快取翻譯結果，減少重複 API 呼叫
  - 🆕 **GUI 快取管理**：完整的快取管理界面，支援查看統計資訊和一鍵清除快取
- 🎨 **多種顯示模式**：
  - GUI：僅顯示翻譯、雙語對照、翻譯在上、原文在上
  - CLI：僅顯示翻譯、雙語對照、翻譯在上、原文在上（相容舊別名 `僅譯文`）
- 🎬 **Netflix 繁體中文字幕風格**：
  - 自動套用 Netflix 繁體中文字幕規範
  - 智慧修正標點符號、引號、數字格式
  - 檢查字符限制（每行最多 16 字符，最多 2 行）
  - 🆕 **智慧自動斷行**：過長字幕自動在標點符號、連接詞或空格處斷行
  - 提供詳細的格式警告和修正統計
  - 可透過 GUI 或 CLI `--netflix-style` / `--no-netflix-style` 啟用或停用
- 🎯 **自訂提示詞**：支援五種內容類型（一般、成人、動畫、電影、英語劇集）和四種翻譯風格
  - GUI 提示詞編輯器與 CLI `prompt show/set/reset/export/import`
  - 🆕 **英語劇集模式**：專為英語影視作品優化，包含人名保留規則和專業術語映射
- 🖱️ **拖放操作**：支援拖放檔案到介面
- 🔧 **智慧衝突處理**：自動處理檔案名稱衝突（覆蓋/重新命名/跳過）
- 🔍 **自動編碼偵測**：自動偵測字幕檔案編碼
- 🆕 **SRT 工具箱**：
  - `extract`：將 SRT 拆分為結構檔 + 純文字檔
  - `assemble`：將翻譯後的文字與結構重組為 SRT
  - `qa`：比對源檔與翻譯檔的結構完整性
  - `cps-audit`：CPS（每秒字元數）可讀性審計

## 📋 Python 版系統需求

- **Python**：3.11 或更高版本
- **網路連接**：使用 API 模式時需要
- **API 金鑰**（依使用模式）：
  - OpenAI：在 `.env` 或環境變數中設定 `OPENAI_API_KEY`，預設推薦 `gpt-6-luna`
  - Google Gemini：在 `.env` 或環境變數中設定 `GOOGLE_API_KEY` / `GEMINI_API_KEY`，使用 `v1`，預設推薦 `gemini-3.5-flash-lite`
  - llama.cpp 模式：需要下載 [llama.cpp](https://github.com/ggml-org/llama.cpp) 並啟動 `llama-server`

## 🔎 目前 Provider 現況

| 層級 | 目前狀態 |
|------|----------|
| 實際翻譯 runtime | `llamacpp`、`openai`、`google` |
| CLI `translate` / `models` / `prompt` 參數 | `llamacpp`、`openai`、`google` |
| GUI provider 下拉 | `llamacpp`、`openai`、`google` |
| 模型 metadata / 可用模型發現 | `llamacpp`、`openai`、`google` |
| `ConfigManager` 對 `user.llm_type` 驗證 | `llamacpp`、`openai`、`google` |
| 取消支援 | `anthropic`、`openrouter` |

> 文件若與程式碼衝突，請以 `src/` 內實作為準。

<a id="python-install"></a>
## 🚀 Python 版快速開始

### 安裝

#### 方法 1：使用 uv（推薦）

```bash
# 克隆儲存庫
git clone https://github.com/charles1018/srt-subtitle-translator.git
cd srt-subtitle-translator

# 使用 uv 安裝依賴
uv sync --all-extras --dev

# 執行程式
uv run srt-translator
```

#### 方法 2：使用 pip

```bash
# 克隆儲存庫
git clone https://github.com/charles1018/srt-subtitle-translator.git
cd srt-subtitle-translator

# 安裝依賴
pip install -r requirements.txt

# 執行程式
python -m srt_translator
```

> `requirements.txt` 目前收斂為 runtime 依賴清單。若要參與開發、執行完整測試或使用 Ruff / Mypy，請改用 `uv sync --all-extras --dev`。

### API 金鑰設定

#### 方法 1：.env 檔案（推薦）

複製範本並填入您的 API 金鑰：

```bash
cp .env.example .env
```

編輯 `.env` 檔案：
```env
# OpenAI API
OPENAI_API_KEY=your-openai-api-key

# Google Gemini API（二擇一）
GOOGLE_API_KEY=your-google-api-key
# 或
GEMINI_API_KEY=your-google-api-key
```

#### 方法 2：直接環境變數

```bash
# Linux/macOS
export OPENAI_API_KEY="your-openai-api-key"
export GOOGLE_API_KEY="your-google-api-key"

# Windows PowerShell
$env:OPENAI_API_KEY="your-openai-api-key"
$env:GOOGLE_API_KEY="your-google-api-key"
```

> **安全提示**：`.env` 檔案已加入 `.gitignore`，不會被提交到版本控制。
>
> **補充**：程式碼目前以 `OPENAI_API_KEY`、`GOOGLE_API_KEY`、`GEMINI_API_KEY` 為唯一支援的金鑰載入方式。若你偏好 shell exports，也屬於相同的環境變數路徑。端到端翻譯 runtime 為 `llamacpp` / `openai` / `google`。

#### llama.cpp（本地模型，直接推理）
需要預先啟動 `llama-server`：

```bash
# 啟動 llama-server（詳細設定請參考 docs/llamacpp-setup-guide.md）
llama-server -m ~/dev/model/your-model.gguf --port 8080 --jinja -c 2048 --parallel 1 --cache-ram 4096
```

如果你使用：

- `Hy-MT2-7B`：建議作為目前 llama.cpp 本地翻譯主力，並在 CLI 顯式指定 `-m Hy-MT2-7B-Q4_K_M`
- `Qwen3.5`：建議再加上 `--reasoning-format deepseek`
- `Gemma 4`：建議改用 `--reasoning off --reasoning-format none`

詳細安裝與設定說明請參閱 [docs/llamacpp-setup-guide.md](docs/llamacpp-setup-guide.md)。

### 基本使用

#### GUI 模式

1. 啟動應用程式：
   ```bash
   uv run srt-translator
   ```

2. 在圖形介面中：
   - 選擇字幕檔案（可拖放）
   - 設定源語言和目標語言
   - 選擇 AI 引擎和模型
   - 調整並發數和顯示模式（目前本地推薦模型為 Hy-MT2-7B；若使用 llama.cpp Qwen3.5，程式會自動限制並發為 1，其他 llama.cpp 模型則會受 server slots 限制）
   - 點擊「開始翻譯」

3. 翻譯完成後，檔案會自動儲存在原檔案目錄

#### CLI 模式

```bash
# 翻譯單一檔案
srt-translator translate video.srt -s 日文 -t 繁體中文

# 使用結構-文本分離模式翻譯（實驗性）
srt-translator translate video.srt -s 英文 -t 繁體中文 --structure-text

# 批次翻譯資料夾
srt-translator translate ./subtitles/ -s 英文 -t 繁體中文 -g anime

# 使用 Google 與 GUI 對齊的翻譯設定
srt-translator translate video.srt -s 日文 -t 繁體中文 -p google --content-type anime --style localized --netflix-style

# 調整顯示模式、輸出目錄與快取
srt-translator translate video.srt -s 英文 -t 繁體中文 --display-mode 翻譯在上 --output-dir ./out --no-cache

# SRT 工具箱
srt-translator extract video.srt
srt-translator assemble video
srt-translator qa source.srt translated.srt
srt-translator cps-audit translated.srt

# 術語表管理
srt-translator glossary create anime -s 日文 -t 繁體中文
srt-translator glossary add anime "進撃の巨人" "進擊的巨人"

# 提示詞管理
srt-translator prompt show -p google --content-type anime
srt-translator prompt export --content-type anime -o ./anime-prompts.json

# 查看可用模型
srt-translator models -p llamacpp
srt-translator models -p google

# 快取管理
srt-translator cache --stats
```

> `translate` 目前可直接使用 `llamacpp`、`openai`、`google`。
> `qa` 結構驗證通過時回傳 `0`；有錯誤時回傳非 `0`。`cps-audit` 則會在偵測到可讀性問題時回傳非 `0`，方便接到 shell script 或 CI。

## 🧯 疑難排解

### `ModuleNotFoundError: No module named 'srt_translator'`

如果執行 GUI 或 CLI 時出現下列錯誤：

```text
Traceback (most recent call last):
  File ".../.venv/bin/srt-translator", line 4, in <module>
    from srt_translator.__main__ import main
ModuleNotFoundError: No module named 'srt_translator'
```

通常代表 `.venv` 內的本專案 editable 安裝狀態損壞，或 `src/` 沒有被正確加入 Python import path。先在專案根目錄執行：

```bash
uv run python -c "import importlib.util; print(importlib.util.find_spec('srt_translator'))"
```

如果輸出是 `None`，請強制重裝本專案套件：

```bash
uv sync --all-extras --dev --reinstall-package srt-subtitle-translator
```

重裝後再確認：

```bash
uv run python -c "import srt_translator; print(srt_translator.__file__)"
uv run srt-translator --help
```

正常情況下，第一個命令應該指向 `src/srt_translator/__init__.py`，第二個命令會顯示 CLI help。若要驗證 GUI 啟動路徑，可執行 `uv run srt-translator`；GUI 進入主迴圈後終端機不會立即返回是正常行為。

請避免手動修改 `.venv` 裡的 `.pth` 或 metadata 檔案；下次 `uv sync` 或重建環境時可能再次被覆蓋。若重裝後仍失敗，再刪除並重建 `.venv`。

## 📚 文檔

- [使用者指南](docs/USER_GUIDE.md) - 詳細使用說明
- [API 文檔](docs/API.md) - 開發者 API 參考
- [開發者指南](docs/DEVELOPMENT.md) - 開發環境設定與貢獻指南
- [llama.cpp 設定指南](docs/llamacpp-setup-guide.md) - llama.cpp 本地模型設定
- [WhisperJAV 設定指南](docs/whisperjav-setup-guide.md) - 日文成人字幕（JAV）上游轉錄工具（anime-whisper + Qwen3-ASR Ensemble）
- [變更日誌](CHANGELOG.md) - 版本更新記錄
- [貢獻指南](CONTRIBUTING.md) - 如何為專案做出貢獻

## 🏗️ 專案架構

```
src/srt_translator/
├── core/              # 核心模組
│   ├── config.py      # 配置管理器
│   ├── cache.py       # 翻譯快取管理
│   ├── glossary.py    # 術語表管理 (1.1.0 新增)
│   ├── models.py      # AI 模型管理
│   └── prompt.py      # 提示詞管理
├── translation/       # 翻譯服務
│   ├── client.py      # API 客戶端
│   └── manager.py     # 翻譯流程管理
├── file_handling/     # 檔案處理
│   └── handler.py     # 字幕檔案處理
├── tools/             # SRT 工具箱 (NEW)
│   └── srt_tools.py   # extract/assemble/qa/cps-audit
├── gui/               # GUI 組件
│   └── components.py  # 圖形介面組件
├── services/          # 服務層
│   └── factory.py     # 服務工廠模式
├── utils/             # 工具模組
│   ├── errors.py      # 錯誤定義
│   ├── helpers.py     # 輔助函數
│   └── logging_config.py
├── cli.py             # CLI 命令列介面 (1.1.0 新增)
└── __main__.py        # 主程式入口
```

### 核心模組說明

| 模組 | 說明 |
|------|------|
| **ConfigManager** | 統一管理應用程式配置，支援多種配置類型 |
| **CacheManager** | 管理翻譯快取，使用 SQLite 儲存翻譯記憶 |
| **GlossaryManager** | 管理術語表，確保專有名詞翻譯一致性 (1.1.0 新增) |
| **ModelManager** | 管理 AI 模型清單，提供模型推薦功能 |
| **PromptManager** | 管理翻譯提示詞，支援多種內容類型和風格 |
| **TranslationClient** | 封裝 API 呼叫，支援多種 AI 引擎 |
| **FileHandler** | 處理字幕檔案的讀取、解析和儲存 |
| **SRT Tools** | 結構-文本分離工具箱：extract/assemble/qa/cps-audit |
| **ServiceFactory** | 服務工廠，統一管理所有服務實例 |

## 🛠️ 開發

### 執行測試

```bash
# 執行所有測試
uv run pytest -v

# 執行單元測試
uv run pytest tests/unit -v

# 執行 E2E 測試
uv run pytest tests/e2e -v

# 生成覆蓋率報告
uv run pytest --cov=src/srt_translator --cov-report=html
```

### 程式碼品質檢查

```bash
# 使用 Ruff 檢查程式碼
uv run ruff check

# 自動修復問題
uv run ruff check --fix

# 型別檢查（可選）
uv run mypy src/srt_translator
```

## 📊 測試狀態

本專案擁有完整的測試體系。以目前非 GUI 基線為準：

- **非 GUI 基線**：957 passed / 0 skipped / 0 warnings
- **測試類型**：unit / integration / e2e / gui marker
- **覆蓋率報告**：`pytest` 預設會產生 `htmlcov/`

## ⚙️ 配置

所有配置檔案位於 `config/` 目錄：

| 檔案 | 說明 |
|------|------|
| `app_config.json` | 應用程式通用設定 |
| `user_settings.json` | 使用者偏好設定 |
| `prompt_config.json` | 翻譯提示詞設定 |
| `model_config.json` | 模型相關設定 |
| `file_handler_config.json` | 檔案處理設定 |
| `cache_config.json` | 快取系統設定 |

## 🎯 效能優化建議

### 🆕 動態並發控制（自適應）

本工具現已支援**自適應並發控制**，根據 API 回應時間自動調整並發數（範圍 2-10）：

- **API 回應快**（< 0.5 秒）：自動增加並發數，提升翻譯速度
- **API 回應慢**（> 1.5 秒）：自動降低並發數，避免過載
- **平滑調整**：使用指數移動平均（EMA）避免頻繁波動
- **預期效果**：平均翻譯時間減少 25%（4 分鐘 → 3 分鐘）

> **llama.cpp / Qwen3.5 例外：** 由於目前 llama.cpp 對 Qwen3.5 仍存在已知並行限制，程式在偵測到 Qwen3.5 家族模型時，會自動將批次翻譯並發數限制為 `1`，以優先確保穩定性。

### 並發數設定（手動模式）

如需手動控制，可根據不同 AI 引擎調整並發數：

- **llama.cpp**：一般建議 1-3；Qwen3.5 建議 1，且目前程式會自動限制
- **OpenAI**：3-6（避免觸發速率限制）
- **Google**：3-8（目前走 GUI / runtime 路徑）

### 🆕 快取系統優化

**智慧快取清理機制**：

- ✅ **觸發閾值**：記憶體使用達 120% 才清理（`CLEANUP_TRIGGER_RATIO = 1.2`）
- ✅ **保留比例**：清理時保留 70% 快取（`CLEANUP_KEEP_RATIO = 0.7`）
- ✅ **預期效果**：快取清理次數減少 88%（82 次 → 5-10 次）
- ✅ **連線管理**：自訂 SQLite context manager 確保連線正確關閉
- 快取自動儲存翻譯結果
- 相同文本和上下文會直接從快取讀取
- 不同模型的翻譯結果分別快取
- 預設快取有效期：30 天

### 🆕 智慧自動斷行

**Netflix 風格後處理器整合**：

- ✅ **智慧分割**：過長字幕自動在標點符號（逗號、頓號）後斷行
- ✅ **優先位置**：連接詞（和、與、或、但）前後、空格處
- ✅ **自動修正**：確保每行不超過字符限制（預設 16 字符）
- ✅ **預期效果**：過長字幕警告減少 77%（133/200 → <30/200）

## 🤝 貢獻

歡迎貢獻！請參閱 [貢獻指南](CONTRIBUTING.md) 了解詳細資訊。

### 快速貢獻步驟

1. Fork 本儲存庫
2. 建立功能分支 (`git checkout -b feature/amazing-feature`)
3. 提交變更 (`git commit -m 'Add some amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing-feature`)
5. 開啟 Pull Request

## 📝 授權條款

本專案採用 MIT 授權條款 - 詳見 [LICENSE](LICENSE) 檔案。

## 🙏 致謝

- [pysrt](https://github.com/byroot/pysrt) - SRT 字幕解析
- [OpenAI](https://openai.com/) - GPT 系列模型
- [Google](https://ai.google.dev/) - Gemini 系列模型
- [llama.cpp](https://llamacpp.ai/) - 本地 LLM 運行平台
- [llama.cpp](https://github.com/ggml-org/llama.cpp) - 高效本地 LLM 推理引擎

## 📮 問題反饋

如果您遇到任何問題或有改進建議，請：

1. 查看 [FAQ](docs/USER_GUIDE.md#faq)
2. 搜尋 [已知問題](https://github.com/charles1018/srt-subtitle-translator/issues)
3. 建立新的 [Issue](https://github.com/charles1018/srt-subtitle-translator/issues/new)

## 🗺️ 後續方向

> 以下為產品 backlog / 長期探索方向，不代表已排入近期版本承諾。實際優先順序以 `src/` 現況、Issue 與維護成本為準。

- 支援更多字幕格式
- 語音識別工作流
- 批量時間軸調整
- 更完整的使用者字典 / 術語表工作流（例如更細緻的 UI 與整理流程）
- Web 介面版本
- 更多主題和自訂選項
- 多人協作翻譯

已落地的相關能力：
- 翻譯品質評估（QA 結構比對 + CPS 可讀性審計）

## 📊 專案統計

- **開發開始**：2023
- **當前版本**：1.3.0
- **Python 需求**：3.11+
- **第一級翻譯 runtime**：llama.cpp / OpenAI / Google
- **已取消納入目前支援範圍**：Anthropic / OpenRouter

---

**Made with ❤️ by charles1018**
