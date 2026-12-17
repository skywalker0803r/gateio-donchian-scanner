# Gate.io 海龜交易法則（唐奇安通道突破）自動掃描與 Telegram 推播機器人 - 開發藍圖計畫書

> **文件目標**：本藍圖提供完整、可直接落地的技術規格與施工步驟。將本文件放入 **`gateio-donchian-scanner`** 專案的 GitHub Codespaces 後，開發者或 AI 輔助工具可嚴格按照本藍圖建立專案、完成開發、進行本地驗證，並透過 GitHub Actions 實現每 4 小時全自動掃描與 Telegram 推播。

## 1. 系統架構與核心目標

### 1.1 專案定位與互補性

* **策略核心**：經典 **海龜交易法則（Donchian Channel Breakout, System 1: 20 / System 2: 55）**。
* **互補價值**：不看均線滯後性，純粹捕捉創 N 根 K 線新高／新低的「單邊強勢動能突破」，與 **`gateio-vegas-scanner`（維加斯通道：中短期趨勢發散）** 及 **`gateio-ttm-squeeze-scanner`（TTM Squeeze：盤整壓縮爆發）** 形成完整的策略鐵三角。
* **全自動排程**：利用免費的 **GitHub Actions** 每 4 小時（K 線收盤後）自動觸發執行。
* **即時推播**：推播至獨立的 Telegram Bot（`TELEGRAM_BOT_TOKEN` 與 `TELEGRAM_CHAT_ID`），每次篩選出 **「剛突破起漲（Top 10）」** 與 **「剛跌破起跌（Top 10）」** 代幣。

### 1.2 技術棧（Tech Stack）

* **語言**：Python 3.11+
* **非同步網路請求**：`aiohttp` + `asyncio`（搭配 `Semaphore` 控制併發與速率限制）
* **資料處理與指標計算**：`pandas` + `numpy`（純 Python/NumPy 實作，不依賴 TA-Lib）
* **排程與部署**：GitHub Actions (`.github/workflows/scan.yml`)
* **通知管道**：Telegram Bot API (`POST https://api.telegram.org/bot<TOKEN>/sendMessage`)

---

## 2. 專案目錄結構

請在專案根目錄建立以下結構：

```text
gateio-donchian-scanner/
├── .github/
│   └── workflows/
│       └── scan.yml              # GitHub Actions 排程與手動觸發設定
├── src/
│   ├── __init__.py
│   ├── config.py                 # 參數集中管理 (週期、限速、濾網門檻)
│   ├── gate_client.py            # Gate.io API v4 非同步抓取與重試機制
│   ├── strategy.py               # 唐奇安通道、ATR、成交量濾網與評分邏輯
│   ├── notifier.py               # Telegram 訊息排版與推播 (含防超長分段)
│   └── main.py                   # 主程式進入點 (編排抓取 -> 計算 -> 排序 -> 推播)
├── requirements.txt              # aiohttp, pandas, numpy, python-dotenv
├── .env.example                  # 本地測試環境變數範本
├── .gitignore                    # 排除 .env, __pycache__ 等
└── README.md
```

---

## 3. Gate.io API v4 串接與限速規格

### 3.1 Base URL 與公開端點（免 API Key）

本專案僅讀取公開行情，**不需要**申請 Gate.io API Key。

* **Base URL**：`https://api.gateio.ws/api/v4`

#### 步驟 A：取得所有交易對與 24h 成交額（流動性初篩）

* **端點**：`GET /spot/tickers`（現貨）或 `GET /futures/usdt/tickers`（合約，可透過 `config.py` 切換）
* **過濾規則**：
  1. 僅保留以 `_USDT` 結尾的交易對。
  2. 排除穩定幣對（`USDC_USDT`, `FDUSD_USDT`, `DAI_USDT`, `TUSD_USDT`, `USDE_USDT` 等）及槓桿代幣（含 `3L`, `3S`, `5L`, `5S`）。
  3. **流動性門檻**：僅保留 24h 成交額 `quote_volume >= MIN_QUOTE_VOLUME_USDT`（預設 `1000000` USDT，可調整）之交易對，先過濾冷門垃圾幣再抓 K 線，總掃描時間可壓縮至 1~2 分鐘內。

#### 步驟 B：批量抓取 K 線資料

* **端點**：`GET /spot/candlesticks`
* **查詢參數**：
  * `currency_pair`：例如 `BTC_USDT`
  * `interval`：預設 `4h`（配合每 4 小時排程；也可透過環境變數切換為 `1h`）
  * `limit`：`100`（足以計算 Donchian 55 與 ATR 20）
* **回傳格式**：`[timestamp, quote_volume, close, high, low, open, base_volume, is_closed]`
* **防未來函數（CRITICAL）**：
  * 務必剔除尚未收盤的最後一根 K 線（`is_closed == "false"`），統一使用最新一根已收盤的 K 線（`t`）進行突破判定。
  * 唐奇安通道上下軌必須由**再往前 $N$ 根（`t-N` 至 `t-1`）**的高低價計算，**嚴禁包含當根 K 線自身的高低價**。

### 3.2 非同步併發與限速設計

* 使用 `asyncio.Semaphore(15)` 控制最大同時連線數。
* 遇到 HTTP `429 Too Many Requests` 或 `5xx` 時實作指數退避重試（Exponential Backoff），最多重試 3 次。

---

## 4. 核心量化邏輯與評分公式

### 4.1 指標定義（經典海龜雙系統）

全部基於已收盤 K 線的 `high`, `low`, `close`, `volume` 計算：

1. **短期通道（System 1 - 進場主訊號）**：
   * `DC_20_HIGH[t]` = $\max(\text{high}_{t-20}, \dots, \text{high}_{t-1})$
   * `DC_20_LOW[t]` = $\min(\text{low}_{t-20}, \dots, \text{low}_{t-1})$
2. **長期通道（System 2 - 大趨勢共振加分）**：
   * `DC_55_HIGH[t]` = $\max(\text{high}_{t-55}, \dots, \text{high}_{t-1})$
   * `DC_55_LOW[t]` = $\min(\text{low}_{t-55}, \dots, \text{low}_{t-1})$
3. **平均真實波幅（`ATR_20`）**：
   * $\text{TR}_t = \max(\text{high}_t - \text{low}_t, \vert \text{high}_t - \text{close}_{t-1} \vert, \vert \text{low}_t - \text{close}_{t-1} \vert)$
   * `ATR_20` = $\text{SMA}(\text{TR}, 20)$
4. **成交量基準（`VOL_MA_20`）**：
   * `VOL_MA_20` = 過去 20 根已收盤 K 線的成交量均值。

### 4.2 進場觸發條件（剛突破第一根，避免追高殺低）

#### 🟢 多頭起漲訊號（Long Breakout）

1. `close[t] > DC_20_HIGH[t]`（當根收盤正式突破前 20 根高點）
2. `close[t-1] <= DC_20_HIGH[t-1]`（前一根尚未突破，確保是「剛啟動」）
3. **成交量濾網**：`volume[t] >= 1.2 * VOL_MA_20[t]`（帶量突破，過濾無量假突破）

#### 🔴 空頭起跌訊號（Short Breakout）

1. `close[t] < DC_20_LOW[t]`（當根收盤正式跌破前 20 根低點）
2. `close[t-1] >= DC_20_LOW[t-1]`（前一根尚未跌破）
3. **成交量濾網**：`volume[t] >= 1.2 * VOL_MA_20[t]`

### 4.3 多因子排序評分公式（Score — 選出 Top 10）

* **突破幅度（ATR 標準化）**：
  * 多頭：`breakout_atr` = $\frac{\text{close}_t - \text{DC\_20\_HIGH}_t}{\text{ATR\_20}_t}$
  * 空頭：`breakout_atr` = $\frac{\text{DC\_20\_LOW}_t - \text{close}_t}{\text{ATR\_20}_t}$
* **量能放大倍數**：`vol_ratio` = $\min(\frac{\text{volume}_t}{\text{VOL\_MA\_20}_t}, 5.0)$（上限截斷於 `5.0`，防止單一異常針爆分）
* **55 期共振加分（`sys2_bonus`）**：若同時突破 55 期高／低點，給予額外加分 `+1.5`
* **綜合分數**：
  $$\text{Score} = (\text{breakout\_atr} \times 2.0) + (\text{vol\_ratio} \times 1.0) + \text{sys2\_bonus}$$

---

## 5. Telegram 推播訊息格式 (`notifier.py`)

使用 HTML `parse_mode`，格式簡潔、方便手機一眼掃描（並注意單則訊息 4096 字元上限，必要時分段發送）：

```html
🐢 <b>Gate.io 海龜突破雷達 (Donchian 20/55)</b>
⏰ 時間：2026-12-17 12:00 UTC+8 | 週期：4H

🚀 <b>剛突破起漲 Top 10</b>
1. <b>BTC_USDT</b> | $105,200 | 量能 2.4x | ATR突破 +0.65 | [55高共振]
...

🔻 <b>剛跌破起跌 Top 10</b>
1. <b>XYZ_USDT</b> | $1.234 | 量能 3.1x | ATR跌破 +0.82 | [20低突破]
...

⚠️ 免責聲明：本訊息為量化指標自動篩選結果，不構成任何投資建議。
```

*(若無符合條件之幣種，亦回報「本輪無符合海龜帶量突破之標的」，確認系統正常存活。)*

---

## 6. GitHub Actions 自動化排程設定 (`.github/workflows/scan.yml`)

```yaml
name: Gate.io Donchian Turtle Scanner

on:
  schedule:
    # 每 4 小時整點後第 2 分鐘執行 (確保 K 線收盤，並與其他策略錯開)
    - cron: '2 */4 * * *'
  workflow_dispatch: # 支援手動點擊立即測試

jobs:
  scan-and-notify:
    runs-on: ubuntu-latest
    timeout-minutes: 10

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt

      - name: Run Donchian Scanner
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          INTERVAL: "4h"
          MIN_QUOTE_VOLUME_USDT: "1000000"
          VOL_RATIO_MIN: "1.2"
          TOP_N: "10"
        run: python -m src.main
```

---

## 7. `requirements.txt` 清單

```text
aiohttp>=3.9.0
pandas>=2.1.0
numpy>=1.26.0
python-dotenv>=1.0.0
```

---

## 8. Codespaces 按圖施工步驟（Checklist）

1. **建立檔案**：依照第 2 節目錄結構建立所有檔案與 `requirements.txt`。
2. **實作 `src/config.py`**：讀取環境變數與策略預設參數（`DC_FAST=20`, `DC_SLOW=55`, `ATR_LEN=20`, `VOL_RATIO_MIN=1.2`, `INTERVAL="4h"`, `TOP_N=10`）。
3. **實作 `src/gate_client.py`**：使用 `aiohttp` 抓取 `/spot/tickers` 與 `/spot/candlesticks`（`limit=100`），內建 `Semaphore(15)` 與 `429` 指數退避重試。
4. **實作 `src/strategy.py`**：實作唐奇安通道（排除當根高低價）、ATR 20、成交量濾網、突破判定與多因子評分排序。
5. **實作 `src/notifier.py`**：格式化 HTML 訊息並發送至 Telegram Bot API。
6. **實作 `src/main.py`**：串接完整流程並加上 `logging`。
7. **本地驗證**：在 Codespaces 設定 `.env` 後執行 `python -m src.main`，確認手機順利收到推播。
8. **上線部署**：Push 至 GitHub，於 **Settings → Secrets and variables → Actions → Repository secrets** 填入 `TELEGRAM_BOT_TOKEN` 與 `TELEGRAM_CHAT_ID`，至 **Actions** 頁面手動觸發 **Run workflow** 完成首次雲端驗證。