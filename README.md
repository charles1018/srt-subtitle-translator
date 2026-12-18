<div align="center">

<img src="rust/gui/icons/128x128.png" width="96" alt="SRT Subtitle Translator 圖示">

# SRT Subtitle Translator

**用 AI 把日文、英文等外語字幕，翻成自然流暢的繁體中文字幕**

拖進字幕 → 按下開始 → 取得排版好的繁中字幕

[![最新版本](https://img.shields.io/github/v/release/charles1018/srt-subtitle-translator?label=%E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC&color=blue)](https://github.com/charles1018/srt-subtitle-translator/releases/latest)
[![平台](https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-Windows%20%7C%20Linux-informational)](#download)
[![CI](https://github.com/charles1018/srt-subtitle-translator/actions/workflows/ci.yml/badge.svg)](https://github.com/charles1018/srt-subtitle-translator/actions/workflows/ci.yml)
[![授權](https://img.shields.io/badge/%E6%8E%88%E6%AC%8A-MIT-green.svg)](LICENSE)

[⬇️ 下載安裝](#download) · [🚀 快速上手](#quick-start) · [⌨️ 命令列版](#cli) · [🧰 進階功能](#features) · [❓ 常見問題](#faq) · [🧑‍💻 開發者](#developers)

<br/>

<img src="docs/images/gui-main.png" width="720" alt="SRT Subtitle Translator 桌面版主畫面：拖放字幕、選擇語言與翻譯服務，按下開始翻譯">

</div>

---

## ✨ 它能做什麼？

<table>
<tr>
<td width="50%" valign="top">

<b>🖱️ 拖放即翻譯</b><br/>
把字幕檔或整個資料夾拖進視窗，按一下就開始，可一次處理多個檔案。

</td>
<td width="50%" valign="top">

<b>🤖 三種 AI 引擎任選</b><br/>
OpenAI、Google Gemini，或在自己電腦上完全離線執行的本機模型。

</td>
</tr>
<tr>
<td valign="top">

<b>🎬 Netflix 風格排版</b><br/>
自動修正標點，每行最多 16 字、最多 2 行，過長的句子自動斷行。

</td>
<td valign="top">

<b>🔤 單語或雙語字幕</b><br/>
可選僅顯示翻譯、雙語對照、翻譯在上、原文在上四種顯示方式。

</td>
</tr>
<tr>
<td valign="top">

<b>📚 術語表</b><br/>
固定人名與專有名詞的譯法，整部作品翻譯前後一致。

</td>
<td valign="top">

<b>💾 翻譯快取</b><br/>
翻過的句子會記住，重新翻譯時直接沿用，省時間也省 API 費用。

</td>
</tr>
</table>

```mermaid
flowchart LR
    A["📄 外語字幕<br/>movie.srt"] --> B["🤖 AI 翻譯<br/>OpenAI / Gemini / 本機模型"]
    B --> C["🎬 Netflix 風格排版<br/>標點修正・自動斷行"]
    C --> D["✅ 繁體中文字幕<br/>movie_繁體中文.srt"]
```

---

<a id="download"></a>
<a id="release-install"></a>

## ⬇️ 下載安裝

> [!TIP]
> **第一次使用，請下載「桌面版」**。有圖形介面、操作最直覺，不需要安裝 Python 或任何開發工具。

前往 **[最新版下載頁](https://github.com/charles1018/srt-subtitle-translator/releases/latest)**，或直接點下表的檔名下載（以 0.1.3 版為例）：

| 作業系統 | 🖥️ 桌面版（推薦） | ⌨️ 命令列版 |
|---|---|---|
| **Windows**（64 位元） | [`srt-translator-gui_0.1.3_x64-setup.exe`](https://github.com/charles1018/srt-subtitle-translator/releases/download/rust-v0.1.3/srt-translator-gui_0.1.3_x64-setup.exe) | [`srt-translator-rs-0.1.3-x86_64-pc-windows-msvc.zip`](https://github.com/charles1018/srt-subtitle-translator/releases/download/rust-v0.1.3/srt-translator-rs-0.1.3-x86_64-pc-windows-msvc.zip) |
| **Ubuntu 22.04 以上** / Debian 系 | [`srt-translator-gui_0.1.3_amd64.deb`](https://github.com/charles1018/srt-subtitle-translator/releases/download/rust-v0.1.3/srt-translator-gui_0.1.3_amd64.deb) | [`srt-translator-rs-0.1.3-x86_64-unknown-linux-gnu.tar.gz`](https://github.com/charles1018/srt-subtitle-translator/releases/download/rust-v0.1.3/srt-translator-rs-0.1.3-x86_64-unknown-linux-gnu.tar.gz) |
| **其他 Linux 發行版** | [`srt-translator-gui_0.1.3_x86_64.AppImage`](https://github.com/charles1018/srt-subtitle-translator/releases/download/rust-v0.1.3/srt-translator-gui_0.1.3_x86_64.AppImage)（免安裝） | 同上 |

> [!NOTE]
> 下載頁的 `Source code` 是原始碼，一般使用者不需要；`.sha256` 是校驗檔，用來確認下載的檔案完整無誤（驗證方式見[常見問題](#faq)）。

### 安裝桌面版

**🪟 Windows**：按兩下 `setup.exe`，依畫面指示完成安裝，之後從「開始」功能表開啟 **SRT Subtitle Translator**。

**🐧 Ubuntu / Debian**：在下載資料夾開啟終端機執行下列指令，再從應用程式選單啟動。

```bash
sudo apt install ./srt-translator-gui_0.1.3_amd64.deb
```

**🐧 AppImage**：不用安裝，加上執行權限後直接開啟。

```bash
chmod +x srt-translator-gui_0.1.3_x86_64.AppImage
./srt-translator-gui_0.1.3_x86_64.AppImage
```

---

<a id="quick-start"></a>

## 🚀 快速上手：三步驟翻譯第一部字幕

### 1️⃣ 選擇翻譯服務

| 服務 | 需要準備 | 費用與隱私 | 推薦模型 |
|---|---|---|---|
| **OpenAI** | [OpenAI API 金鑰](https://platform.openai.com/api-keys) | 💳 依 OpenAI 方案計費<br/>☁️ 字幕會傳送給 OpenAI | `gpt-6-luna` |
| **Google Gemini** | [Google AI Studio 金鑰](https://aistudio.google.com/apikey) | 💳 依 Google 方案計費<br/>☁️ 字幕會傳送給 Google | `gemini-3.5-flash-lite` |
| **本機模型**（llama.cpp） | 獨立顯示卡（建議 8 GB VRAM 以上）<br/>＋自行架設 `llama-server`（[架設教學](docs/llamacpp-setup-guide.md)） | 🆓 免費、可離線<br/>🔒 字幕不會離開你的電腦 | `Hy-MT2-7B-Q4_K_M` |

> [!TIP]
> **不知道選哪個？** 想馬上試用，選 OpenAI 或 Gemini；重視隱私或翻譯量很大，選本機模型。
> 下載的程式**不含**本機模型和伺服器，使用本機模式前需要另外準備。

### 2️⃣ 設定 API 金鑰（使用本機模型可跳過）

**① 找到設定資料夾**（資料夾不存在就自己建立一個）：

| 你使用的版本 | 設定資料夾 |
|---|---|
| Windows 桌面版 | `%APPDATA%\srt-subtitle-translator\`（可直接貼到檔案總管的網址列開啟） |
| Linux 桌面版 | `~/.local/share/srt-subtitle-translator/` |
| 命令列版 | 執行指令時所在的資料夾 |

**② 在資料夾裡新增一個名為 `.env` 的純文字檔**，寫入你選用服務的金鑰（只需要填一個）：

```env
# 使用 OpenAI
OPENAI_API_KEY=sk-你的金鑰

# 使用 Google Gemini（GOOGLE_API_KEY 或 GEMINI_API_KEY 擇一）
GOOGLE_API_KEY=你的金鑰
```

**③ 存檔後重新啟動程式。**

> [!WARNING]
> - 檔名必須剛好是 `.env`，**不能是 `.env.txt`**。用 Windows 記事本存檔時，「存檔類型」請選「所有檔案 (\*.\*)」。
> - `.env` 裡有你的金鑰，**請勿上傳或分享給他人**。

<details>
<summary>進階：改用環境變數，或了解設定資料夾的讀取順序</summary>

<br/>

- 金鑰也可以直接設成系統環境變數（`OPENAI_API_KEY`、`GOOGLE_API_KEY`、`GEMINI_API_KEY`），效果相同。
- Linux 若設定了 `XDG_DATA_HOME`，設定資料夾會改成 `$XDG_DATA_HOME/srt-subtitle-translator/`。
- 桌面版若從已經有 `config/` 資料夾的目錄啟動，會優先使用該目錄，其次才檢查執行檔旁的 `config/`。這時請把 `.env` 和 `config/` 放在同一層。

</details>

### 3️⃣ 開始翻譯

1. 開啟程式，把字幕檔（或整個資料夾）**拖進視窗**，或按「**選擇檔案**」。
2. 設定「**來源語言**」與「**目標語言**」，例如英文 → 繁體中文。
3. 在「**LLM 類型**」選擇剛才準備好的服務，並確認「**模型**」。
4. 在「**顯示模式**」選擇「僅顯示翻譯」或「雙語對照」。
5. 按「**▶ 開始翻譯**」（快捷鍵 `Ctrl+Enter`）。

🎉 **完成！** 翻譯好的字幕會存在原檔案旁邊，例如 `movie.srt` → `movie_繁體中文.srt`。

<details>
<summary>🎛️ 其他翻譯選項說明</summary>

<br/>

| 選項 | 說明 |
|---|---|
| 內容類型 | 依字幕類型套用專用提示詞：一般（`general`）、成人（`adult`）、動畫（`anime`）、電影（`movie`）、英語劇集（`english_drama`，保留人名並對應專業術語） |
| 翻譯風格 | 標準（`standard`）、直譯（`literal`）、在地化（`localized`）、專業（`specialized`） |
| 顯示模式 | 僅顯示翻譯、雙語對照、翻譯在上、原文在上 |
| Netflix 風格 | 套用 Netflix 繁體中文字幕規範：修正標點與數字格式、每行最多 16 字、最多 2 行 |
| 批次翻譯（合併請求） | 把多句字幕合併成一次請求，減少 API 呼叫與 token 用量；若翻譯後行數對不上，會自動退回逐句翻譯 |
| 並行請求 | 同時送出的請求數量。本機模型建議 1–3，OpenAI 建議 3–6，Gemini 建議 3–8 |
| 提示詞編輯 | 自訂各內容類型的翻譯提示詞，隨時可「重置為預設」 |

</details>

---

<a id="cli"></a>

## ⌨️ 命令列版（CLI）

適合想批次處理、寫腳本自動化的使用者。解壓縮後即可使用，不需安裝。

**🪟 Windows**：完整解壓縮 ZIP，在含有 `srt-translator-rs.exe` 的資料夾開啟 PowerShell，把字幕檔和 `.env` 放在同一個資料夾：

```powershell
.\srt-translator-rs.exe version
.\srt-translator-rs.exe translate .\movie.srt -s 英文 -t 繁體中文 -p openai -o .\out
```

**🐧 Linux**：

```bash
tar -xzf srt-translator-rs-0.1.3-x86_64-unknown-linux-gnu.tar.gz
cd srt-translator-rs-0.1.3-x86_64-unknown-linux-gnu
./srt-translator-rs version
./srt-translator-rs translate movie.srt -s 英文 -t 繁體中文 -p openai -o ./out
```

翻譯結果會存到 `out/` 資料夾（不存在時會自動建立）。

### 常用參數

| 參數 | 說明 | 範例 |
|---|---|---|
| `-s` / `-t` | 來源語言 / 目標語言 | `-s 日文 -t 繁體中文` |
| `-p` | 翻譯服務：`openai`、`google`、`llamacpp`（預設） | `-p google` |
| `-m` | 指定模型，省略時使用推薦模型 | `-m Hy-MT2-7B-Q4_K_M` |
| `-o` | 輸出資料夾，預設與原檔相同 | `-o ./out` |
| `-d` | 顯示模式 | `-d 雙語對照` |
| `-g` | 套用術語表（可指定多個） | `-g anime` |
| `--content-type` | 內容類型 | `--content-type anime` |
| `--structure-text` | 批次翻譯（合併請求） | |

> [!TIP]
> - 輸入可以是**整個資料夾**，會一併翻譯裡面所有字幕檔。
> - 使用本機模型時請明確指定模型：`-p llamacpp -m Hy-MT2-7B-Q4_K_M`。
> - 執行 `translate --help` 可查看所有參數。

---

<a id="features"></a>

## 🧰 進階功能

以下功能可在命令列版（`srt-translator-rs`）與 Python 版（`srt-translator`）使用，範例以命令列版為準。

<details>
<summary><b>📚 術語表</b>：固定人名與專有名詞的譯法</summary>

<br/>

```bash
# 建立術語表並新增詞條
srt-translator-rs glossary create anime -s 日文 -t 繁體中文
srt-translator-rs glossary add anime "進撃の巨人" "進擊的巨人"

# 翻譯時套用
srt-translator-rs translate video.srt -s 日文 -t 繁體中文 -g anime
```

另支援 `list`、`show`、`remove`、`delete`，以及 JSON / CSV / TXT 格式的 `import` / `export`。

</details>

<details>
<summary><b>🧪 SRT 工具箱</b>：拆分、重組與品質檢查</summary>

<br/>

| 指令 | 用途 |
|---|---|
| `extract video.srt` | 把字幕拆成「結構檔（編號、時間軸）」與「純文字檔」 |
| `assemble video` | 把翻譯後的純文字與結構檔重新組回 SRT |
| `qa source.srt translated.srt` | 比對原檔與譯檔的結構是否一致 |
| `cps-audit translated.srt` | 檢查每秒字數（CPS），找出讀不完的字幕 |

`qa` 與 `cps-audit` 發現問題時會回傳非 0 結束碼，方便接進腳本或 CI 自動檢查。

</details>

<details>
<summary><b>✍️ 提示詞管理</b>：自訂翻譯指示</summary>

<br/>

```bash
srt-translator-rs prompt show -p google --content-type anime
srt-translator-rs prompt export --content-type anime -o ./anime-prompts.json
```

另有 `set`、`reset`、`import`。桌面版可直接在「提示詞編輯」視窗修改。

</details>

<details>
<summary><b>💾 快取與模型</b>：查看快取統計、列出可用模型</summary>

<br/>

```bash
srt-translator-rs cache --stats      # 快取統計（另有 --clear、--optimize、--export、--import）
srt-translator-rs models -p google   # 列出可用模型
```

翻譯快取存在本機 SQLite 資料庫，預設保留 30 天；不同模型、語言與風格的結果會分開記錄。翻譯時加上 `--no-cache` 可略過快取。

</details>

更完整的操作說明請看 📖 [使用者指南](docs/USER_GUIDE.md)。

---

<a id="faq"></a>

## ❓ 常見問題

<details>
<summary><b>翻譯好的字幕存在哪裡？</b></summary>

<br/>

預設存在原字幕旁邊，檔名會加上目標語言，例如 `movie.srt` → `movie_繁體中文.srt`。翻譯完成時，程式訊息也會顯示完整的儲存路徑。命令列版可用 `-o` 指定其他資料夾。

</details>

<details>
<summary><b>已經設定金鑰，程式還是說找不到？</b></summary>

<br/>

請依序檢查：

1. 檔名是否真的是 `.env`，而不是 `.env.txt`（Windows 可在檔案總管開啟「副檔名」顯示來確認）。
2. `.env` 是否放在正確的[設定資料夾](#quick-start)。
3. 變數名稱是否拼對：`OPENAI_API_KEY`、`GOOGLE_API_KEY` 或 `GEMINI_API_KEY`。
4. 存檔後是否已**重新啟動**程式。

</details>

<details>
<summary><b>Windows 跳出「Windows 已保護您的電腦」？</b></summary>

<br/>

安裝程式目前沒有數位簽章，Windows SmartScreen 可能會攔下。確認檔案是從本專案的 [Releases 頁面](https://github.com/charles1018/srt-subtitle-translator/releases)下載後，點「**其他資訊**」→「**仍要執行**」即可。若想再確認檔案完整性，可參考下一題比對 SHA256。

</details>

<details>
<summary><b>如何驗證下載的檔案（SHA256）？</b></summary>

<br/>

把檔案和同名的 `.sha256` 校驗檔下載到同一個資料夾：

- **Windows**（PowerShell）：執行 `Get-FileHash .\檔名 -Algorithm SHA256`，比對輸出值和 `.sha256` 檔裡的內容是否相同。
- **Linux**：執行 `sha256sum -c 檔名.sha256`，顯示 `OK` 即代表檔案完整。

</details>

<details>
<summary><b>使用雲端服務要花多少錢？</b></summary>

<br/>

依 OpenAI / Google 的官方計價與字幕長度而定。想省錢可以：保持翻譯快取開啟（重翻同一句不再計費）、勾選「批次翻譯（合併請求）」減少請求次數，或改用免費的本機模型。

</details>

<details>
<summary><b>本機模型需要什麼樣的電腦？</b></summary>

<br/>

推薦模型 `Hy-MT2-7B-Q4_K_M` 檔案約 4.6 GB，建議使用 8 GB VRAM 以上的獨立顯示卡，可將模型完整載入顯示卡記憶體，速度最快。模型下載與 `llama-server` 啟動方式請看 [llama.cpp 設定指南](docs/llamacpp-setup-guide.md)。

</details>

<details>
<summary><b>支援哪些字幕格式？</b></summary>

<br/>

以 **SRT** 為主。`.vtt`、`.ass`、`.ssa` 也能讀取，但目前一律以 SRT 解析器處理，只有符合 SRT 區塊結構的內容會被翻譯，建議先轉成 SRT 再翻譯。

</details>

<details>
<summary><b>有 macOS 版嗎？</b></summary>

<br/>

目前 Releases 只提供 Windows 與 Linux 版本。macOS 使用者可以改用 [Python 原始碼版](#python-install)。

</details>

<details>
<summary><b>人名翻譯前後不一致怎麼辦？</b></summary>

<br/>

建立[術語表](#features)，把人名和專有名詞的固定譯法加進去，翻譯時用 `-g 術語表名稱` 套用。另外，選對「內容類型」（例如動畫、英語劇集）也有助於人名與術語的處理。

</details>

找不到答案？歡迎到 [Issues](https://github.com/charles1018/srt-subtitle-translator/issues) 搜尋或[提出新問題](https://github.com/charles1018/srt-subtitle-translator/issues/new)。

---

<a id="python-install"></a>

## 🐍 Python 原始碼版

> [!NOTE]
> 一般使用者建議直接下載上方的[桌面版](#download)。Python 版適合 macOS 使用者，或想修改、參與開發的人。

**需求**：Python 3.11 以上、Git，建議搭配 [uv](https://docs.astral.sh/uv/)。

```bash
# 1. 下載原始碼
git clone https://github.com/charles1018/srt-subtitle-translator.git
cd srt-subtitle-translator

# 2. 安裝（擇一）
uv sync --all-extras --dev                              # 推薦：uv
python -m venv .venv && source .venv/bin/activate && pip install -e .   # 或：pip

# 3. 設定金鑰（使用本機模型可跳過）
cp .env.example .env     # 再用文字編輯器填入金鑰

# 4. 啟動圖形介面
uv run srt-translator    # 用 pip 安裝的話，直接執行 srt-translator
```

命令列用法與上方[命令列版](#cli)相同，只要把 `srt-translator-rs` 換成 `srt-translator`，例如：

```bash
uv run srt-translator translate video.srt -s 日文 -t 繁體中文 -p google --content-type anime
```

<details>
<summary>疑難排解：<code>ModuleNotFoundError: No module named 'srt_translator'</code></summary>

<br/>

這通常代表 `.venv` 內本專案的 editable 安裝狀態損壞。請在專案根目錄強制重裝：

```bash
uv sync --all-extras --dev --reinstall-package srt-subtitle-translator
```

重裝後確認：

```bash
uv run python -c "import srt_translator; print(srt_translator.__file__)"   # 應指向 src/srt_translator/__init__.py
uv run srt-translator --help                                              # 應顯示 CLI 說明
```

請避免手動修改 `.venv` 裡的 `.pth` 或 metadata 檔案；若重裝後仍失敗，刪除 `.venv` 後重新執行 `uv sync`。

</details>

---

<a id="developers"></a>

## 🧑‍💻 開發者專區

Releases 提供的桌面版與命令列版由 [`rust/`](rust/) 的 Rust 實作建置（CLI＋Tauri v2 GUI）；Python 實作（[`src/`](src/)）是行為規格的來源，行為變更需兩邊同步。Rust 版的建置與驗證方式見 [`rust/PORTING_PLAN.md`](rust/PORTING_PLAN.md)。

```bash
uv run pytest -v                                        # 執行全部測試
uv run pytest --cov=src/srt_translator --cov-report=html   # 產生覆蓋率報告
uv run ruff check                                       # 程式碼檢查（加 --fix 自動修正）
uv run mypy src/srt_translator                          # 型別檢查
```

<details>
<summary>📁 Python 專案結構</summary>

<br/>

```text
src/srt_translator/
├── core/              # 核心：設定、快取、術語表、模型、提示詞
├── translation/       # 翻譯 API 客戶端
├── services/          # 服務工廠與批次翻譯流程
├── file_handling/     # 字幕檔讀取、解析與儲存
├── tools/             # SRT 工具箱：extract / assemble / qa / cps-audit
├── gui/               # 圖形介面
├── utils/             # 錯誤處理、Netflix 風格後處理、日誌
├── cli.py             # 命令列介面
└── __main__.py        # 程式進入點
```

</details>

<details>
<summary>⚙️ 設定檔（<code>config/</code>）</summary>

<br/>

| 檔案 | 說明 |
|---|---|
| `user_settings.json` | 使用者偏好（翻譯服務、模型、並行數等） |
| `model_config.json` | 服務網址、模型別名、速率限制 |
| `prompt_config.json` | 翻譯提示詞 |
| `cache_config.json` | 快取設定 |
| `file_handler_config.json` | 檔案處理（輸出衝突時覆寫／重新命名／略過） |
| `app_config.json` | 應用程式通用設定 |

</details>

### 📚 文件索引

| 文件 | 內容 |
|---|---|
| [使用者指南](docs/USER_GUIDE.md) | 完整操作說明與 FAQ |
| [llama.cpp 設定指南](docs/llamacpp-setup-guide.md) | 本機模型下載與 `llama-server` 架設 |
| [英語劇集翻譯指南](docs/ENGLISH_DRAMA_GUIDE.md) | `english_drama` 內容類型的使用方式 |
| [WhisperJAV 設定指南](docs/whisperjav-setup-guide.md) | 日文影片轉字幕的上游語音辨識工具 |
| [開發者指南](docs/DEVELOPMENT.md) · [API 文件](docs/API.md) · [測試說明](docs/TESTING.md) | 開發環境、程式介面與測試 |
| [變更日誌](CHANGELOG.md) · [貢獻指南](CONTRIBUTING.md) | 版本紀錄與參與方式 |

---

## 📄 授權與致謝

本專案採用 [MIT 授權](LICENSE)。感謝以下專案與服務：

[pysrt](https://github.com/byroot/pysrt) · [llama.cpp](https://github.com/ggml-org/llama.cpp) · [Tauri](https://tauri.app/) · [OpenCC](https://github.com/BYVoid/OpenCC) · [Hy-MT2](https://huggingface.co/tencent/Hy-MT2-7B-GGUF) · [OpenAI](https://openai.com/) · [Google Gemini](https://ai.google.dev/)

<div align="center">

<br/>

**Made with ❤️ by [charles1018](https://github.com/charles1018)**

如果這個工具對你有幫助，歡迎給個 ⭐ Star！

</div>
