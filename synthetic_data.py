"""
THIS MODULE PRODUCES FAKE, RANDOM-WALK PRICE DATA.

It exists ONLY so the backtester can be unit-tested and demo-run without network
access to Dukascopy (not in this environment's allowed domains). It is NOT real
EUR/USD price history and NO conclusions about strategy expectancy should ever be
drawn from a run against this data. Real research must use actual Dukascopy exports
loaded via data_pipeline.py.
"""
import numpy as np
import pandas as pd


def generate_fake_5m_series(start="2023-01-02", periods_days=60, seed=42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    start_ts = pd.Timestamp(start, tz="UTC")
    bars_per_day = 288  # 24h * 12 (5-min bars), weekends thinned below
    n = periods_days * bars_per_day

    idx = pd.date_range(start_ts, periods=n, freq="5min")
    # drop weekend bars (Sat, Sun) to mimic FX closure
    mask = ~idx.dayofweek.isin([5, 6])
    idx = idx[mask]
    n = len(idx)

    # random walk with mild drift regime switches, in EUR/USD-realistic price range
    steps = rng.normal(loc=0, scale=0.00012, size=n)
    # inject occasional regime drift
    drift = np.zeros(n)
    for start_i in range(0, n, 2000):
        drift[start_i:start_i + 2000] = rng.choice([-1, 0, 1]) * 0.000005
    price = 1.0800 + np.cumsum(steps + drift)

    spread_noise = rng.normal(0, 0.00003, size=n)
    open_ = price
    close_ = price + spread_noise
    high_ = np.maximum(open_, close_) + np.abs(rng.normal(0, 0.00006, size=n))
    low_ = np.minimum(open_, close_) - np.abs(rng.normal(0, 0.00006, size=n))

    df = pd.DataFrame({
        "open": open_, "high": high_, "low": low_, "close": close_,
    }, index=idx)
    df.index.name = "open_time"
    df["close_time"] = df.index + pd.Timedelta(minutes=5)
    return df
