"""
Module 1 (4H regime) and Module 2 (1H bias). Both causal — ADX/EMA already computed
backward-only in indicators.py.
"""
import pandas as pd
from . import config
from . import indicators


def classify_regime(df: pd.DataFrame) -> pd.Series:
    """Returns a Series of labels: BULLISH_TREND, BEARISH_TREND, RANGE, UNCLEAR."""
    adx_series = indicators.adx(df, config.ADX_PERIOD)
    ema_fast = indicators.ema(df["close"], config.EMA_FAST)
    ema_slow = indicators.ema(df["close"], config.EMA_SLOW)

    labels = []
    for i in range(len(df)):
        a = adx_series.iloc[i]
        ef = ema_fast.iloc[i]
        es = ema_slow.iloc[i]
        c = df["close"].iloc[i]

        if pd.isna(a) or pd.isna(ef) or pd.isna(es):
            labels.append("UNCLEAR")
            continue

        if a > config.ADX_TREND_THRESHOLD:
            if ef > es and c > ef:
                labels.append("BULLISH_TREND")
            elif ef < es and c < ef:
                labels.append("BEARISH_TREND")
            else:
                labels.append("UNCLEAR")
        elif a < config.ADX_RANGE_THRESHOLD:
            labels.append("RANGE")
        else:
            labels.append("UNCLEAR")

    return pd.Series(labels, index=df.index)


def htf_bias_as_of(regime_4h: pd.Series, df_4h_close_times: pd.Series,
                    regime_1h: pd.Series, df_1h_close_times: pd.Series,
                    as_of_time: pd.Timestamp):
    """
    Look up the latest COMPLETED 4H and 1H regime as of `as_of_time`, using only
    bars whose close_time <= as_of_time. Returns "BULLISH", "BEARISH", or None.
    """
    valid_4h = df_4h_close_times[df_4h_close_times <= as_of_time]
    valid_1h = df_1h_close_times[df_1h_close_times <= as_of_time]
    if valid_4h.empty or valid_1h.empty:
        return None

    r4 = regime_4h.loc[valid_4h.index[-1]]
    r1 = regime_1h.loc[valid_1h.index[-1]]

    if r4 == "BULLISH_TREND" and r1 in ("BULLISH_TREND",):
        return "BULLISH"
    if r4 == "BEARISH_TREND" and r1 in ("BEARISH_TREND",):
        return "BEARISH"
    return None
