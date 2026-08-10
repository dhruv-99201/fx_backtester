"""
Aggregates a base 5M OHLC series up into 15M/1H/4H, all UTC-indexed, with weekend
gaps flagged (excluded from ATR/displacement, never treated as tradeable bars).

For real research, replace `load_5m_from_dukascopy_csv` with an actual Dukascopy
tick/1-min export loader that resamples ticks into 5M first, then call
`build_all_timeframes` on the result. This module does not fabricate or
interpolate any missing candle.
"""
import pandas as pd
from . import config
from . import indicators


def build_all_timeframes(df_5m: pd.DataFrame) -> dict:
    """df_5m must have open/high/low/close, index=open_time (UTC), close_time column."""
    frames = {"5M": _finalize(df_5m, "5min")}

    for label, rule in [("15M", "15min"), ("1H", "1h"), ("4H", "4h")]:
        agg = df_5m.resample(rule, label="left", closed="left").agg({
            "open": "first", "high": "max", "low": "min", "close": "last",
        }).dropna(how="any")
        frames[label] = _finalize(agg, rule)

    return frames


def _finalize(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    df = df.copy()
    df["open_time"] = df.index
    df["close_time"] = df.index + pd.tseries.frequencies.to_offset(rule)
    df = flag_weekend_gaps(df)
    df["atr"] = indicators.atr(df, config.ATR_PERIOD)
    return df


def flag_weekend_gaps(df: pd.DataFrame) -> pd.DataFrame:
    """Mark bars that fall inside the weekend closure window. These are excluded
    from ATR/displacement logic downstream by virtue of being flagged, not deleted
    (deleting would corrupt swing-index continuity)."""
    dow = df.index.dayofweek  # Mon=0 ... Sun=6
    hour = df.index.hour
    is_weekend_gap = (
        ((dow == 4) & (hour >= 21)) |  # Friday after 21:00 UTC
        (dow == 5) |                    # all Saturday
        ((dow == 6) & (hour < 21))      # Sunday before 21:00 UTC
    )
    df["is_weekend_gap"] = is_weekend_gap
    return df
