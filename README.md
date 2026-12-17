# gateio-donchian-scanner

Gate.io 現貨唐奇安 20/55 海龜突破掃描器。程式會篩選流動性足夠的 USDT 現貨交易對、抓取已收盤的 4 小時 K 線、偵測剛突破的多頭與空頭訊號，並透過 Telegram 推播。

## 功能

- Gate.io API v4 公開行情，不需要 API Key。
- 只掃描 `_USDT` 現貨交易對。
- 排除指定穩定幣及含槓桿後綴的交易對。
- 使用成交額流動性門檻先篩選交易對，再抓取 K 線。
- 唐奇安 20/55 突破、ATR 20、成交量濾網與多因子評分。
- Telegram 訊息支援 HTML 格式及 4096 字元分段。
- GitHub Actions 每 4 小時整點後第 2 分鐘執行，也支援手動觸發。

## 專案結構

```text
.github/workflows/scan.yml
src/
  config.py
  gate_client.py
  strategy.py
  notifier.py
  main.py
.env.example
requirements.txt
```

## 本地執行

```bash
python -m pip install -r requirements.txt
cp .env.example .env
```

編輯 `.env`，設定 Telegram 憑證與所需參數：

```dotenv
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
INTERVAL=4h
MIN_QUOTE_VOLUME_USDT=1000000
VOL_RATIO_MIN=1.2
TOP_N=10
```

執行：

```bash
python -m src.main
```

未設定 Telegram 憑證時，程式仍會完成掃描並將格式化訊息印到終端機。

## GitHub Actions

在 repository 的 **Settings → Secrets and variables → Actions → Repository secrets** 設定：

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Workflow 可透過排程或 **Actions → Run workflow** 手動觸發。

排程為 `2 */4 * * *`（UTC），即每 4 小時整點後第 2 分鐘執行。

## 策略規則

- 多頭：最新已收盤 K 線收盤價突破前 20 根高點；前一根尚未突破；當根成交量至少為過去 20 根平均的 1.2 倍。
- 空頭：最新已收盤 K 線收盤價跌破前 20 根低點；前一根尚未跌破；當根成交量至少為過去 20 根平均的 1.2 倍。
- 唐奇安上下軌計算不包含當根。
- 未收盤的最後一根 K 線會被排除。

綜合分數：

```text
(突破幅度 / ATR × 2.0) + (成交量倍數，上限 5.0) + 55 期共振加分
```

若同時突破 55 期通道，額外加分 1.5。

## 驗證

目前已完成：

- Python 模組語法編譯。
- 合成唐奇安多頭突破資料測試。
- Gate.io 公開 API 即時連線與流動性篩選。
- 完整掃描流程執行。

Telegram 運作需要在本地 `.env` 或 GitHub Actions secrets 提供有效憑證。

## 免責聲明

本專案為量化指標自動篩選工具，不構成任何投資建議。