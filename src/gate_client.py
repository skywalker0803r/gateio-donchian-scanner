import asyncio
import random
from typing import Any

import aiohttp

from .config import GATE_API_BASE


class GateClient:
    def __init__(self, session: aiohttp.ClientSession, market_type: str = "spot", semaphore_limit: int = 15):
        self.session = session
        self.market_type = market_type
        self.semaphore = asyncio.Semaphore(semaphore_limit)

    async def _request(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{GATE_API_BASE}/{path.lstrip('/')}"
        for attempt in range(4):
            try:
                async with self.semaphore:
                    async with self.session.get(url, params=params) as response:
                        if response.status == 429 or response.status >= 500:
                            if attempt >= 3:
                                response.raise_for_status()
                            retry_after = response.headers.get("Retry-After")
                            delay = float(retry_after) if retry_after and retry_after.isdigit() else (2 ** attempt + random.random())
                            await asyncio.sleep(delay)
                            continue
                        response.raise_for_status()
                        return await response.json()
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt >= 3:
                    raise
                await asyncio.sleep(2 ** attempt + random.random())
        raise RuntimeError(f"Request failed after retries: {url}")

    async def fetch_tickers(self) -> list[dict[str, Any]]:
        endpoint = "spot/tickers" if self.market_type == "spot" else "futures/usdt/tickers"
        return await self._request(endpoint)

    async def fetch_candlesticks(self, currency_pair: str, interval: str, limit: int) -> list[list[Any]]:
        endpoint = "spot/candlesticks" if self.market_type == "spot" else "futures/usdt/candlesticks"
        params = {"currency_pair": currency_pair, "interval": interval, "limit": limit}
        return await self._request(endpoint, params)
