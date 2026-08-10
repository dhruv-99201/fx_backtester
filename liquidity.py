"""
Liquidity pools (prior day/week highs-lows, equal highs/lows, major swings) and
sweep detection. Every pool carries a `confirmed_at` — the earliest time the pool
level was actually knowable — so target selection can filter to pools that existed
BEFORE trade entry (V0.2 Section: "known at the time of entry").
"""
from dataclasses import dataclass
from enum import Enum
import pandas as pd

from . import config
from .structure import Swing, SwingType


class PoolSide(Enum):
    BUY_SIDE = "BUY_SIDE"    # liquidity resting above price (sell-stops/short-stops... i.e. highs)
    SELL_SIDE = "SELL_SIDE"  # liquidity resting below price (lows)


@dataclass
class LiquidityPool:
    time: pd.Timestamp        # time of the level itself
    confirmed_at: pd.Timestamp  # earliest time this level was usable (causal)
    price: float
    side: PoolSide
    source: str                # e.g. "PREV_DAY_HIGH", "SWING_LOW", "EQUAL_HIGHS"


def daily_prev_levels(df_1h: pd.DataFrame) -> list[LiquidityPool]:
    """
    Build previous-UTC-day high/low pools from 1H bars. Each day's high/low becomes
    usable only once that UTC day has fully closed (confirmed_at = next day 00:00 UTC).
    """
    pools: list[LiquidityPool] = []
    df = df_1h.copy()
    df["date"] = df.index.tz_convert("UTC").date if df.index.tz is not None else df.index.date

    grouped = df.groupby("date")
    dates = sorted(grouped.groups.keys())

    for d in dates:
        day_df = grouped.get_group(d)
        day_high = day_df["high"].max()
        day_low = day_df["low"].min()
        day_close_time = day_df["close_time"].max()
        # confirmed only after the day fully closes
        pools.append(LiquidityPool(day_close_time, day_close_time, day_high, PoolSide.BUY_SIDE, "PREV_DAY_HIGH"))
        pools.append(LiquidityPool(day_close_time, day_close_time, day_low, PoolSide.SELL_SIDE, "PREV_DAY_LOW"))

    return pools


def weekly_prev_levels(df_1h: pd.DataFrame) -> list[LiquidityPool]:
    pools: list[LiquidityPool] = []
    df = df_1h.copy()
    iso = df.index.isocalendar()
    df["yearweek"] = list(zip(iso["year"], iso["week"]))

    grouped = df.groupby("yearweek")
    for _, wk_df in grouped:
        wk_high = wk_df["high"].max()
        wk_low = wk_df["low"].min()
        wk_close_time = wk_df["close_time"].max()
        pools.append(LiquidityPool(wk_close_time, wk_close_time, wk_high, PoolSide.BUY_SIDE, "PREV_WEEK_HIGH"))
        pools.append(LiquidityPool(wk_close_time, wk_close_time, wk_low, PoolSide.SELL_SIDE, "PREV_WEEK_LOW"))

    return pools


def swing_pools(swings: list[Swing]) -> list[LiquidityPool]:
    pools = []
    for s in swings:
        side = PoolSide.BUY_SIDE if s.kind == SwingType.HIGH else PoolSide.SELL_SIDE
        pools.append(LiquidityPool(s.time, s.confirmed_at, s.price, side, "MAJOR_SWING"))
    return pools


def equal_level_pools(swings: list[Swing], atr_at_time, tolerance_mult=config.EQUAL_LEVEL_TOLERANCE_ATR) -> list[LiquidityPool]:
    """Cluster swings of the same kind within tolerance*ATR to flag 'equal highs/lows'."""
    pools = []
    for kind, source_name, side in [
        (SwingType.HIGH, "EQUAL_HIGHS", PoolSide.BUY_SIDE),
        (SwingType.LOW, "EQUAL_LOWS", PoolSide.SELL_SIDE),
    ]:
        same_kind = sorted([s for s in swings if s.kind == kind], key=lambda s: s.confirmed_at)
        used = set()
        for i, s1 in enumerate(same_kind):
            if i in used:
                continue
            atr_val = atr_at_time(s1.confirmed_at)
            if atr_val is None or pd.isna(atr_val):
                continue
            tol = tolerance_mult * atr_val
            cluster = [s1]
            for j in range(i + 1, len(same_kind)):
                if j in used:
                    continue
                if abs(same_kind[j].price - s1.price) <= tol:
                    cluster.append(same_kind[j])
                    used.add(j)
            if len(cluster) >= 2:
                avg_price = sum(c.price for c in cluster) / len(cluster)
                confirmed_at = max(c.confirmed_at for c in cluster)
                pools.append(LiquidityPool(confirmed_at, confirmed_at, avg_price, side, source_name))
    return pools


def pools_known_as_of(pools: list[LiquidityPool], as_of_time: pd.Timestamp) -> list[LiquidityPool]:
    return [p for p in pools if p.confirmed_at <= as_of_time]


@dataclass
class SweepEvent:
    time: pd.Timestamp        # close time of the reclaim bar (when sweep is confirmed)
    pool: LiquidityPool
    direction: str             # "BULLISH" (sell-side swept -> reclaim up) or "BEARISH"
    sweep_extreme: float       # the extreme price reached during the sweep


def detect_sweeps(df_15m: pd.DataFrame, pools: list[LiquidityPool],
                   reclaim_bars: int = config.SWEEP_RECLAIM_BARS) -> list[SweepEvent]:
    """
    For each bar, check if its low/high trades through any pool level KNOWN AT THAT
    TIME (pool.confirmed_at <= this bar's open_time), then within `reclaim_bars`
    subsequent bars price closes back on the other side of that level.
    """
    events: list[SweepEvent] = []
    n = len(df_15m)

    for i in range(n):
        bar_open_time = df_15m.index[i]
        bar_close_time = df_15m["close_time"].iloc[i]
        low_i = df_15m["low"].iloc[i]
        high_i = df_15m["high"].iloc[i]

        available_pools = [p for p in pools if p.confirmed_at <= bar_open_time]

        for pool in available_pools:
            if pool.side == PoolSide.SELL_SIDE and low_i < pool.price:
                # sell-side liquidity taken -> look for bullish reclaim within window
                for j in range(i, min(i + 1 + reclaim_bars, n)):
                    if df_15m["close"].iloc[j] > pool.price:
                        events.append(SweepEvent(
                            time=df_15m["close_time"].iloc[j],
                            pool=pool,
                            direction="BULLISH",
                            sweep_extreme=low_i,
                        ))
                        break
            elif pool.side == PoolSide.BUY_SIDE and high_i > pool.price:
                for j in range(i, min(i + 1 + reclaim_bars, n)):
                    if df_15m["close"].iloc[j] < pool.price:
                        events.append(SweepEvent(
                            time=df_15m["close_time"].iloc[j],
                            pool=pool,
                            direction="BEARISH",
                            sweep_extreme=high_i,
                        ))
                        break

    return events
