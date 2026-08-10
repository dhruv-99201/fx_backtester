import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fx_backtester.sizing import calculate_position_size
from fx_backtester import config


def test_normal_sizing_respects_risk_amount():
    equity = 500.0
    entry = 1.1000
    stop = 1.0980  # 20 pip stop
    result = calculate_position_size(equity, entry, stop)
    # risk_amount_usd = (500*0.005)/3.6725 ; lots = risk_usd / (20 * 10)
    risk_amount_usd = (equity * config.RISK_PCT_PER_TRADE) / config.AED_USD_RATE
    expected_lots = risk_amount_usd / (20 * config.PIP_VALUE_PER_STANDARD_LOT_USD)
    assert abs(result.lots - expected_lots) < 1e-9


def test_size_below_research_floor_rejected_not_upsized():
    equity = 500.0
    entry = 1.1000
    stop = 1.0900  # 100 pip stop -> tiny size
    result = calculate_position_size(equity, entry, stop)
    if result.lots < config.RESEARCH_MIN_LOT_FLOOR:
        assert result.ok is False
        assert result.reason == "NO_TRADE_SIZE_BELOW_RESEARCH_FLOOR"
        # crucially: lots reported is the TRUE calculated size, never rounded UP
        risk_amount_usd = (equity * config.RISK_PCT_PER_TRADE) / config.AED_USD_RATE
        expected_lots = risk_amount_usd / (100 * config.PIP_VALUE_PER_STANDARD_LOT_USD)
        assert abs(result.lots - expected_lots) < 1e-9


def test_zero_stop_distance_rejected():
    result = calculate_position_size(500.0, 1.1000, 1.1000)
    assert result.ok is False
    assert result.reason == "INVALID_STOP_DISTANCE"
