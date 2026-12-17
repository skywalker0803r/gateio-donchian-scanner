import os

from dotenv import load_dotenv

load_dotenv()


def env_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def env_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


GATE_API_BASE = os.getenv("GATE_API_BASE", "https://api.gateio.ws/api/v4").rstrip("/")
MARKET_TYPE = os.getenv("MARKET_TYPE", "spot").lower()
INTERVAL = os.getenv("INTERVAL", "4h")
MIN_QUOTE_VOLUME_USDT = env_float("MIN_QUOTE_VOLUME_USDT", 1_000_000)
DC_FAST = env_int("DC_FAST", 20)
DC_SLOW = env_int("DC_SLOW", 55)
ATR_LEN = env_int("ATR_LEN", 20)
VOL_RATIO_MIN = env_float("VOL_RATIO_MIN", 1.2)
TOP_N = env_int("TOP_N", 10)
KLINE_LIMIT = env_int("KLINE_LIMIT", 100)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
