import html
from datetime import datetime, timedelta, timezone
from typing import Iterable

import aiohttp

from .config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

MAX_MESSAGE_LENGTH = 4096


def format_price(value: float) -> str:
    if value >= 100:
        return f"${value:,.2f}"
    if value >= 1:
        return f"${value:,.3f}"
    return f"${value:,.6f}"


def format_signal(signal: dict, side: str) -> str:
    pair = html.escape(str(signal["pair"]))
    resonance = " [55高共振]" if side == "long" and signal["resonance"] else ""
    resonance = " [55低共振]" if side == "short" and signal["resonance"] else resonance
    breakout = ("ATR突破" if side == "long" else "ATR跌破")
    return (
        f"{format_price(signal['close'])} | 量能 {signal['vol_ratio']:.1f}x | "
        f"{breakout} +{signal['breakout_atr']:.2f}{resonance}"
    )


def format_message(longs: Iterable[dict], shorts: Iterable[dict], interval: str) -> str:
    longs = list(longs)
    shorts = list(shorts)
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M UTC+8")
    lines = [
        "🐢 <b>Gate.io 海龜突破雷達 (Donchian 20/55)</b>",
        f"⏰ 時間：{now} | 週期：{html.escape(interval.upper())}",
        "",
        "🚀 <b>剛突破起漲 Top 10</b>",
    ]
    if longs:
        lines.extend(f"{i}. <b>{html.escape(str(s['pair']))}</b> | {format_signal(s, 'long')}" for i, s in enumerate(longs, 1))
    else:
        lines.append("本輪無符合海龜帶量突破之標的")

    lines.extend(["", "🔻 <b>剛跌破起跌 Top 10</b>"])
    if shorts:
        lines.extend(f"{i}. <b>{html.escape(str(s['pair']))}</b> | {format_signal(s, 'short')}" for i, s in enumerate(shorts, 1))
    else:
        lines.append("本輪無符合海龜帶量突破之標的")

    lines.extend(["", "⚠️ 免責聲明：本訊息為量化指標自動篩選結果，不構成任何投資建議。"])
    return "\n".join(lines)


def split_message(message: str) -> list[str]:
    if len(message) <= MAX_MESSAGE_LENGTH:
        return [message]
    chunks: list[str] = []
    current = ""
    for line in message.splitlines(keepends=True):
        if len(current) + len(line) > MAX_MESSAGE_LENGTH:
            if current:
                chunks.append(current)
            current = line
        else:
            current += line
    if current:
        chunks.append(current)
    return chunks


async def send_telegram(message: str, session: aiohttp.ClientSession) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be configured")

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    for chunk in split_message(message):
        async with session.post(url, json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }) as response:
            if response.status >= 400:
                body = await response.text()
                raise RuntimeError(f"Telegram API error {response.status}: {body}")
