from dataclasses import dataclass
from . import config


@dataclass
class SizingResult:
    ok: bool
    lots: float
    risk_amount_aed: float
    stop_distance_pips: float
    reason: str = ""


def calculate_position_size(equity_aed: float, entry: float, stop: float) -> SizingResult:
    risk_amount_aed = equity_aed * config.RISK_PCT_PER_TRADE
    risk_amount_usd = risk_amount_aed / config.AED_USD_RATE

    stop_distance_pips = abs(entry - stop) / config.PIP_SIZE
    if stop_distance_pips <= 0:
        return SizingResult(False, 0.0, risk_amount_aed, stop_distance_pips, "INVALID_STOP_DISTANCE")

    lots = risk_amount_usd / (stop_distance_pips * config.PIP_VALUE_PER_STANDARD_LOT_USD)

    if lots < config.RESEARCH_MIN_LOT_FLOOR:
        return SizingResult(False, lots, risk_amount_aed, stop_distance_pips,
                             "NO_TRADE_SIZE_BELOW_RESEARCH_FLOOR")

    return SizingResult(True, lots, risk_amount_aed, stop_distance_pips, "OK")
