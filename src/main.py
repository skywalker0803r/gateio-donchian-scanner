import asyncio
import logging

import aiohttp

from .config import (
    INTERVAL,
    KLINE_LIMIT,
    MARKET_TYPE,
    MIN_QUOTE_VOLUME_USDT,
    TOP_N,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
)
from .gate_client import GateClient
from .notifier import format_message, send_telegram
from .strategy import analyze_candles, candles_to_dataframe

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

STABLE_COINS = {
    "USDC_USDT", "FDUSD_USDT", "DAI_USDT", "TUSD_USDT", "USDE_USDT",
    "USDT_USDT", "UST_USDT", "BUSD_USDT",
}
LEVERAGED_SUFFIXES = ("3L", "3S", "5L", "5S")


def is_tradeable(pair: str) -> bool:
    if not pair.endswith("_USDT") or pair in STABLE_COINS:
        return False
    base = pair[:-5]
    if base.upper().endswith(LEVERAGED_SUFFIXES):
        return False
    return True


async def scan() -> tuple[list[dict], list[dict]]:
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        client = GateClient(session, market_type=MARKET_TYPE)
        tickers = await client.fetch_tickers()
        candidates = []
        for ticker in tickers:
            pair = ticker.get("currency_pair") or ticker.get("contract")
            if not pair or not is_tradeable(pair):
                continue
            quote_volume = ticker.get("quote_volume")
            try:
                quote_volume = float(quote_volume)
            except (TypeError, ValueError):
                continue
            if quote_volume >= MIN_QUOTE_VOLUME_USDT:
                candidates.append((pair, quote_volume))

        logger.info("Liquidity filter selected %d pairs", len(candidates))

        async def fetch_and_analyze(pair: str) -> dict | None:
            candles = await client.fetch_candlesticks(pair, INTERVAL, KLINE_LIMIT)
            frame = candles_to_dataframe(candles, market_type=MARKET_TYPE)
            return analyze_candles(frame, pair)

        results = await asyncio.gather(*(fetch_and_analyze(pair) for pair, _ in candidates))
        signals = [signal for signal in results if signal is not None]
        longs = sorted((s for s in signals if s["side"] == "long"), key=lambda s: s["score"], reverse=True)[:TOP_N]
        shorts = sorted((s for s in signals if s["side"] == "short"), key=lambda s: s["score"], reverse=True)[:TOP_N]
        return longs, shorts


async def main() -> None:
    longs, shorts = await scan()
    message = format_message(longs, shorts, INTERVAL)
    logger.info("Scan complete: %d longs, %d shorts", len(longs), len(shorts))
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.warning("Telegram credentials not configured; print message instead")
        print(message)
        return

    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        await send_telegram(message, session)
    logger.info("Telegram notification sent")


if __name__ == "__main__":
    asyncio.run(main())
