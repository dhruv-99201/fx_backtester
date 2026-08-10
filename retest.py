import pandas as pd
from . import config


def find_retest_entry(df_5m: pd.DataFrame, atr_5m: pd.Series, start_pos: int,
                       structural_level: float, direction: str,
                       invalidation_level: float,
                       window_bars: int = config.RETEST_WINDOW_BARS_5M):
    """
    Starting from `start_pos` (first 5M bar at/after structure confirmation time),
    scan up to window_bars for the first bar that:
      - touches within RETEST_ATR_MULT * ATR of structural_level
      - closes back in the intended direction
      - does not close through invalidation_level
    Returns the bar position of the qualifying retest bar, or None if it times out
    or an invalidating close occurs first.
    """
    n = len(df_5m)
    end = min(start_pos + window_bars, n)

    for pos in range(start_pos, end):
        atr_val = atr_5m.iloc[pos]
        if pd.isna(atr_val):
            continue
        tolerance = config.RETEST_ATR_MULT * atr_val

        close_ = df_5m["close"].iloc[pos]
        low_ = df_5m["low"].iloc[pos]
        high_ = df_5m["high"].iloc[pos]

        if direction == "BULLISH":
            if close_ < invalidation_level:
                return None  # invalidated
            touched = low_ <= structural_level + tolerance
            closed_in_direction = close_ > structural_level - tolerance and close_ >= df_5m["open"].iloc[pos]
            if touched and closed_in_direction and close_ > invalidation_level:
                return pos
        else:  # BEARISH
            if close_ > invalidation_level:
                return None  # invalidated
            touched = high_ >= structural_level - tolerance
            closed_in_direction = close_ < structural_level + tolerance and close_ <= df_5m["open"].iloc[pos]
            if touched and closed_in_direction and close_ < invalidation_level:
                return pos

    return None
