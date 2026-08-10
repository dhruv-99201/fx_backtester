import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from fx_backtester.structure import detect_swings, detect_bos_choch, SwingType
from fx_backtester import config


def _synthetic_df(prices):
    idx = pd.date_range("2023-01-02", periods=len(prices), freq="15min", tz="UTC")
    df = pd.DataFrame({
        "open": prices, "high": [p + 0.0002 for p in prices],
        "low": [p - 0.0002 for p in prices], "close": prices,
    }, index=idx)
    df["open_time"] = df.index
    df["close_time"] = df.index + pd.Timedelta(minutes=15)
    return df


def test_swing_high_detected_at_local_peak():
    # clean peak at position 10, N=3 for a fast test
    prices = [1.1000 + 0.0001 * i for i in range(10)] + [1.1010] + [1.1000 - 0.0001 * i for i in range(10)]
    df = _synthetic_df(prices)
    swings = detect_swings(df, n=3)
    highs = [s for s in swings if s.kind == SwingType.HIGH]
    # the swing's stored price is the bar's HIGH (1.1010 + 0.0002 offset from _synthetic_df)
    assert any(abs(s.price - 1.1012) < 1e-9 for s in highs)


def test_swing_confirmed_at_is_after_swing_time():
    prices = [1.1000 + 0.0001 * i for i in range(10)] + [1.1010] + [1.1000 - 0.0001 * i for i in range(10)]
    df = _synthetic_df(prices)
    swings = detect_swings(df, n=3)
    for s in swings:
        assert s.confirmed_at > s.time, "confirmed_at must be strictly after the swing bar itself"


def test_bos_fires_on_close_beyond_confirmed_swing():
    # build a clear up-swing structure: peak, pullback, then break higher
    prices = (
        [1.1000] * 4 + [1.1000 + 0.0001 * i for i in range(5)] +  # rise to a peak
        [1.1005 - 0.0001 * i for i in range(5)] +                  # pullback (creates confirmed swing high)
        [1.1000 + 0.0002 * i for i in range(10)]                   # break above prior high
    )
    df = _synthetic_df(prices)
    swings = detect_swings(df, n=3)
    from fx_backtester.indicators import atr
    atr_series = atr(df, 5)
    events = detect_bos_choch(df, swings, atr_series)
    assert any(e.kind in ("BOS", "CHOCH") and e.direction == "BULLISH" for e in events)
