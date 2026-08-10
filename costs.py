"""
V1 research cost assumptions (V0.2 Module 8). These are NOT broker-confirmed values.
They exist as named config constants specifically so they can be swept later for
sensitivity testing (V0.1 §34).
"""
from . import config


def entry_price_with_spread(raw_price: float, direction: str) -> float:
    """Buying pays the ask (raw + half spread); selling receives the bid (raw - half spread)."""
    half_spread = (config.SPREAD_PIPS * config.PIP_SIZE) / 2
    if direction == "BULLISH":
        return raw_price + half_spread
    return raw_price - half_spread


def exit_price_with_spread(raw_price: float, direction: str) -> float:
    """Closing a long = selling (receive bid); closing a short = buying (pay ask)."""
    half_spread = (config.SPREAD_PIPS * config.PIP_SIZE) / 2
    if direction == "BULLISH":
        return raw_price - half_spread
    return raw_price + half_spread


def apply_stop_slippage(stop_price: float, direction: str) -> float:
    """Adverse slippage applied only to stop-loss fills."""
    slip = config.SLIPPAGE_PIPS_ON_STOP * config.PIP_SIZE
    if direction == "BULLISH":
        return stop_price - slip  # long stop fills lower than intended
    return stop_price + slip      # short stop fills higher than intended
