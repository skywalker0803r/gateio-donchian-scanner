from typing import Any

import numpy as np
import pandas as pd

from .config import DC_FAST, DC_SLOW, ATR_LEN, VOL_RATIO_MIN


def candles_to_dataframe(candles: list[list[Any]], market_type: str = "spot") -> pd.DataFrame:
    if not candles:
        return pd.DataFrame()

    columns = ["timestamp", "quote_volume", "close", "high", "low", "open", "base_volume", "is_closed"]
    rows = candles if len(candles[0]) >= 8 else [row + [True] * (8 - len(row)) for row in candles]
    frame = pd.DataFrame(rows, columns=columns)
    frame = frame[frame["is_closed"].astype(str).str.lower().isin(("true", "1", "yes"))]
    if frame.empty:
        return frame

    frame["timestamp"] = pd.to_numeric(frame["timestamp"], errors="coerce")
    for column in ("close", "high", "low", "open", "quote_volume", "base_volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    volume_column = "base_volume" if market_type == "spot" else "base_volume"
    frame["volume"] = frame[volume_column]
    frame = frame.dropna(subset=["timestamp", "close", "high", "low", "volume"]).sort_values("timestamp")
    return frame.reset_index(drop=True)


def analyze_candles(frame: pd.DataFrame, currency_pair: str) -> dict[str, Any] | None:
    if frame.empty or len(frame) <= DC_SLOW:
        return None

    high = frame["high"].to_numpy(dtype=float)
    low = frame["low"].to_numpy(dtype=float)
    close = frame["close"].to_numpy(dtype=float)
    volume = frame["volume"].to_numpy(dtype=float)
    t = len(frame) - 1

    dc_fast_high = high[t - DC_FAST:t].max() if t >= DC_FAST else np.nan
    dc_slow_high = high[t - DC_SLOW:t].max() if t >= DC_SLOW else np.nan
    dc_fast_low = low[t - DC_FAST:t].min() if t >= DC_FAST else np.nan
    dc_slow_low = low[t - DC_SLOW:t].min() if t >= DC_SLOW else np.nan
    if not np.isfinite([dc_fast_high, dc_slow_high, dc_fast_low, dc_slow_low]).all():
        return None

    if t >= DC_FAST + 1:
        prior_fast_high = high[t - DC_FAST - 1:t - 1].max()
        prior_fast_low = low[t - DC_FAST - 1:t - 1].min()
    else:
        return None

    true_range = np.zeros(t + 1)
    for i in range(1, t + 1):
        true_range[i] = max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
    atr = true_range[t - ATR_LEN + 1:t + 1].mean()
    vol_ma = volume[t - 20:t].mean()
    if atr <= 0 or not np.isfinite(vol_ma) or vol_ma <= 0:
        return None

    vol_ratio = min(volume[t] / vol_ma, 5.0)
    common = {
        "pair": currency_pair,
        "close": close[t],
        "volume": volume[t],
        "vol_ratio": vol_ratio,
        "atr": atr,
    }

    if close[t] > dc_fast_high and close[t - 1] <= prior_fast_high and vol_ratio >= VOL_RATIO_MIN:
        breakout_atr = (close[t] - dc_fast_high) / atr
        sys2_bonus = 1.5 if close[t] > dc_slow_high else 0.0
        return {**common, "side": "long", "breakout_atr": breakout_atr, "sys2_bonus": sys2_bonus,
                "score": breakout_atr * 2.0 + vol_ratio + sys2_bonus,
                "resonance": close[t] > dc_slow_high}

    if close[t] < dc_fast_low and close[t - 1] >= prior_fast_low and vol_ratio >= VOL_RATIO_MIN:
        breakout_atr = (dc_fast_low - close[t]) / atr
        sys2_bonus = 1.5 if close[t] < dc_slow_low else 0.0
        return {**common, "side": "short", "breakout_atr": breakout_atr, "sys2_bonus": sys2_bonus,
                "score": breakout_atr * 2.0 + vol_ratio + sys2_bonus,
                "resonance": close[t] < dc_slow_low}

    return None
