"""
Swing highs/lows use a fractal definition (N bars each side). Critically, a swing
at position i is only KNOWABLE once the N bars to its right have closed — its
`confirmed_at` timestamp is the close time of bar (i + N), never bar i's own time.

BOS/CHOCH at bar i may only reference swings whose confirmed_at <= open_time(bar i).
This is enforced by filtering, and is directly covered by tests/test_lookahead.py.
"""
from dataclasses import dataclass
from enum import Enum
import pandas as pd

from . import config


class SwingType(Enum):
    HIGH = "HIGH"
    LOW = "LOW"


@dataclass
class Swing:
    index_pos: int
    time: pd.Timestamp        # time of the swing bar itself
    price: float
    kind: SwingType
    confirmed_at: pd.Timestamp  # close time of bar (index_pos + N) -- NOT visible before this


class StructureState(Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    UNKNOWN = "UNKNOWN"


@dataclass
class StructureEvent:
    time: pd.Timestamp        # close time of the bar that produced the break (knowable at this time)
    kind: str                 # "BOS" or "CHOCH"
    direction: str             # "BULLISH" or "BEARISH"
    level: float               # the swing level broken
    bar_index_pos: int


def detect_swings(df: pd.DataFrame, n: int = config.SWING_N) -> list[Swing]:
    """
    df must have columns high, low and a 'close_time' column (bar close timestamp)
    and be sorted ascending by time. Uses simple fractal rule: bar i is a swing high
    if its high is the max among [i-n, i+n]; mirrored for swing low.
    """
    swings: list[Swing] = []
    highs = df["high"].values
    lows = df["low"].values
    close_times = df["close_time"]  # keep as Series to preserve tz-awareness
    n_bars = len(df)

    for i in range(n, n_bars - n):
        window_high = highs[i - n: i + n + 1]
        window_low = lows[i - n: i + n + 1]

        if highs[i] == window_high.max() and (window_high == highs[i]).sum() == 1:
            swings.append(Swing(
                index_pos=i,
                time=df.index[i],
                price=highs[i],
                kind=SwingType.HIGH,
                confirmed_at=close_times.iloc[i + n],
            ))
        if lows[i] == window_low.min() and (window_low == lows[i]).sum() == 1:
            swings.append(Swing(
                index_pos=i,
                time=df.index[i],
                price=lows[i],
                kind=SwingType.LOW,
                confirmed_at=close_times.iloc[i + n],
            ))

    swings.sort(key=lambda s: s.confirmed_at)
    return swings


def latest_confirmed_swing(swings: list[Swing], as_of_time: pd.Timestamp, kind: SwingType):
    """Return the most recent swing of `kind` with confirmed_at <= as_of_time, else None."""
    candidates = [s for s in swings if s.kind == kind and s.confirmed_at <= as_of_time]
    if not candidates:
        return None
    return max(candidates, key=lambda s: s.confirmed_at)


def detect_bos_choch(df: pd.DataFrame, swings: list[Swing], atr_series: pd.Series) -> list[StructureEvent]:
    """
    Walk bars in order. At each bar i, only swings confirmed strictly before this
    bar's OPEN time are eligible (guarantees no lookahead: this bar cannot be used
    to both form the swing being broken and break it).
    """
    events: list[StructureEvent] = []
    state = StructureState.UNKNOWN

    open_times = df["open_time"] if "open_time" in df.columns else df.index
    close_times = df["close_time"]

    for pos in range(len(df)):
        bar_open_time = open_times.iloc[pos] if hasattr(open_times, "iloc") else open_times[pos]
        bar_close_time = close_times.iloc[pos]
        close_price = df["close"].iloc[pos]
        atr_val = atr_series.iloc[pos]
        if pd.isna(atr_val):
            continue

        buffer = config.BOS_ATR_BUFFER * atr_val

        recent_high = latest_confirmed_swing(swings, bar_open_time, SwingType.HIGH)
        recent_low = latest_confirmed_swing(swings, bar_open_time, SwingType.LOW)

        if recent_high is not None and close_price > recent_high.price + buffer:
            direction = "BULLISH"
            kind = "CHOCH" if state == StructureState.BEARISH else "BOS"
            events.append(StructureEvent(bar_close_time, kind, direction, recent_high.price, pos))
            state = StructureState.BULLISH

        elif recent_low is not None and close_price < recent_low.price - buffer:
            direction = "BEARISH"
            kind = "CHOCH" if state == StructureState.BULLISH else "BOS"
            events.append(StructureEvent(bar_close_time, kind, direction, recent_low.price, pos))
            state = StructureState.BEARISH

    return events
