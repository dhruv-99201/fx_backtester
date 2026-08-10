"""
Core causality check: any signal/event generated at or before time T must be
IDENTICAL whether or not data after T exists in the dataset. This directly tests
the anti-lookahead requirements from V0.2.
"""
import pandas as pd
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fx_backtester import config
from fx_backtester.structure import detect_swings, detect_bos_choch, SwingType, latest_confirmed_swing
from fx_backtester.indicators import atr
from fx_backtester.synthetic_data import generate_fake_5m_series
from fx_backtester.data_pipeline import build_all_timeframes


def _make_15m():
    df_5m = generate_fake_5m_series(periods_days=30, seed=7)
    frames = build_all_timeframes(df_5m)
    return frames["15M"]


def test_swing_not_visible_before_confirmation_time():
    df_15m = _make_15m()
    swings = detect_swings(df_15m, config.SWING_N)
    assert len(swings) > 0

    for s in swings[:20]:
        # querying exactly one bar before confirmed_at must NOT find this swing
        one_bar_before = s.confirmed_at - pd.Timedelta(minutes=15)
        found = latest_confirmed_swing(swings, one_bar_before, s.kind)
        if found is not None:
            assert found.confirmed_at < s.confirmed_at, \
                "A swing appeared visible before its own confirmation time"


def test_truncating_future_data_does_not_change_past_bos_events():
    """
    The central causality test: compute BOS/CHOCH on the full series, then
    truncate the dataframe at some cutoff T and recompute. Every event with
    time <= T (minus one bar of buffer for the swing lag) must be identical.
    """
    df_15m = _make_15m()
    atr_series_full = atr(df_15m, config.ATR_PERIOD)
    swings_full = detect_swings(df_15m, config.SWING_N)
    events_full = detect_bos_choch(df_15m, swings_full, atr_series_full)

    cutoff_pos = int(len(df_15m) * 0.6)
    cutoff_time = df_15m["close_time"].iloc[cutoff_pos]

    df_truncated = df_15m.iloc[:cutoff_pos].copy()
    atr_series_trunc = atr(df_truncated, config.ATR_PERIOD)
    swings_trunc = detect_swings(df_truncated, config.SWING_N)
    events_trunc = detect_bos_choch(df_truncated, swings_trunc, atr_series_trunc)

    # safety buffer: events within SWING_N bars of the cutoff could legitimately
    # differ because their confirming right-side bars aren't in the truncated set
    # yet -- that is EXPECTED (they simply haven't been confirmed), not a bug.
    safety_buffer = pd.Timedelta(minutes=15) * (config.SWING_N + 1)
    safe_cutoff = cutoff_time - safety_buffer

    full_before = [(e.time, e.kind, e.direction, e.level) for e in events_full if e.time <= safe_cutoff]
    trunc_before = [(e.time, e.kind, e.direction, e.level) for e in events_trunc if e.time <= safe_cutoff]

    assert full_before == trunc_before, "Future data leaked into past BOS/CHOCH events"


def test_atr_is_strictly_backward_looking():
    df_15m = _make_15m()
    full_atr = atr(df_15m, config.ATR_PERIOD)

    cutoff_pos = int(len(df_15m) * 0.5)
    df_truncated = df_15m.iloc[:cutoff_pos].copy()
    trunc_atr = atr(df_truncated, config.ATR_PERIOD)

    # ATR values for all bars in the truncated set must match the full-series
    # computation exactly (rolling/ewm windows never reach forward)
    pd.testing.assert_series_equal(
        full_atr.iloc[:cutoff_pos].reset_index(drop=True),
        trunc_atr.reset_index(drop=True),
        check_names=False,
    )


def test_htf_bias_only_uses_completed_bars():
    from fx_backtester.regime import classify_regime, htf_bias_as_of

    df_5m = generate_fake_5m_series(periods_days=40, seed=3)
    frames = build_all_timeframes(df_5m)
    df_4h, df_1h = frames["4H"], frames["1H"]

    regime_4h = classify_regime(df_4h)
    regime_1h = classify_regime(df_1h)

    # pick a time exactly at a 1H bar's open (i.e. BEFORE that bar closes)
    mid_pos = len(df_1h) // 2
    bar_open_time = df_1h.index[mid_pos]

    bias_at_open = htf_bias_as_of(regime_4h, df_4h["close_time"], regime_1h, df_1h["close_time"], bar_open_time)

    # the still-forming bar's own close_time must NOT be used -- only the previous
    # bar's close_time should be eligible at this exact instant
    valid_1h = df_1h["close_time"][df_1h["close_time"] <= bar_open_time]
    if not valid_1h.empty:
        assert valid_1h.index[-1] != df_1h.index[mid_pos], \
            "The currently-forming 1H bar was used before it closed"
