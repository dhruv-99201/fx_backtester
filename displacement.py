import pandas as pd
from . import config


def detect_displacement(df_15m: pd.DataFrame, atr_series: pd.Series, direction: str,
                         search_from_pos: int, max_bars: int = config.DISPLACEMENT_WINDOW_BARS_15M):
    """
    Search forward from `search_from_pos` (inclusive) for up to max_bars for a bar
    satisfying the displacement definition in the intended direction. This looks
    FORWARD in bar index but is only ever called at a point where those bars have
    already occurred in the historical replay (i.e., the caller only invokes this
    once real time has advanced past those bars) -- see backtester.py orchestration.
    Returns the bar position of the displacement bar, or None.
    """
    n = len(df_15m)
    end = min(search_from_pos + max_bars, n)

    for pos in range(search_from_pos, end):
        atr_val = atr_series.iloc[pos]
        if pd.isna(atr_val) or atr_val == 0:
            continue
        o = df_15m["open"].iloc[pos]
        c = df_15m["close"].iloc[pos]
        h = df_15m["high"].iloc[pos]
        l = df_15m["low"].iloc[pos]

        body = abs(c - o)
        rng = h - l
        if rng == 0:
            continue

        if body < config.DISPLACEMENT_ATR_MULT * atr_val:
            continue

        if direction == "BULLISH":
            close_location = (c - l) / rng  # 1.0 = closed at the high
            if close_location >= (1 - config.DISPLACEMENT_CLOSE_LOCATION) and c > o:
                return pos
        else:  # BEARISH
            close_location = (h - c) / rng  # 1.0 = closed at the low
            if close_location >= (1 - config.DISPLACEMENT_CLOSE_LOCATION) and c < o:
                return pos

    return None
