import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from fx_backtester.backtester import simulate_trade
from fx_backtester import config


def _bars_df(rows):
    """rows: list of (open, high, low, close)"""
    idx = pd.date_range("2023-01-02 10:00", periods=len(rows), freq="5min", tz="UTC")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx)
    df["close_time"] = df.index + pd.Timedelta(minutes=5)
    return df


def test_same_bar_sl_and_tp_resolves_conservatively_as_sl():
    # long trade: entry=1.1000, stop=1.0980, target=1.1040
    # bar 0 (entry bar, no hit), bar 1 touches BOTH stop and target
    rows = [
        (1.1000, 1.1005, 1.0995, 1.1000),
        (1.1000, 1.1045, 1.0975, 1.1010),  # both stop (1.0980) and target (1.1040) touched
    ]
    df = _bars_df(rows)
    result = simulate_trade(df, entry_pos=0, entry=1.1000, stop=1.0980, target=1.1040, direction="BULLISH")
    assert result["exit_reason"] == "AMBIGUOUS_SAME_BAR_SL_TP"
    assert result["result_r"] < 0  # resolved as a loss, not a win


def test_clean_tp_only_resolves_as_tp():
    rows = [
        (1.1000, 1.1005, 1.0995, 1.1000),
        (1.1000, 1.1045, 1.0995, 1.1042),  # only target touched
    ]
    df = _bars_df(rows)
    result = simulate_trade(df, entry_pos=0, entry=1.1000, stop=1.0980, target=1.1040, direction="BULLISH")
    assert result["exit_reason"] == "TP"
    assert result["result_r"] > 0


def test_clean_sl_only_resolves_as_sl():
    rows = [
        (1.1000, 1.1005, 1.0995, 1.1000),
        (1.1000, 1.1010, 1.0975, 1.0978),  # only stop touched
    ]
    df = _bars_df(rows)
    result = simulate_trade(df, entry_pos=0, entry=1.1000, stop=1.0980, target=1.1040, direction="BULLISH")
    assert result["exit_reason"] == "SL"
    assert result["result_r"] < 0
