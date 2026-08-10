import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from fx_backtester.risk_manager import RiskState
from fx_backtester import config


def test_consecutive_losses_reset_on_win():
    rs = RiskState()
    t = pd.Timestamp("2023-01-02 10:00", tz="UTC")
    rs.register_trade_open(t)
    rs.register_trade_close(-2.5, t)
    rs.register_trade_open(t)
    rs.register_trade_close(-2.5, t)
    assert rs.consecutive_losses == 2
    assert rs.consecutive_loss_limit_hit() is True

    rs.register_trade_open(t)
    rs.register_trade_close(5.0, t)  # a win
    assert rs.consecutive_losses == 0
    assert rs.consecutive_loss_limit_hit() is False


def test_breakeven_does_not_reset_or_increment():
    rs = RiskState()
    t = pd.Timestamp("2023-01-02 10:00", tz="UTC")
    rs.register_trade_open(t)
    rs.register_trade_close(-2.5, t)
    assert rs.consecutive_losses == 1

    rs.register_trade_open(t)
    rs.register_trade_close(0.0, t)  # breakeven
    assert rs.consecutive_losses == 1  # unchanged, neither reset nor incremented


def test_consecutive_loss_counter_resets_at_new_utc_day():
    rs = RiskState()
    day1 = pd.Timestamp("2023-01-02 23:00", tz="UTC")
    day2 = pd.Timestamp("2023-01-03 01:00", tz="UTC")

    rs.register_trade_open(day1)
    rs.register_trade_close(-2.5, day1)
    rs.register_trade_open(day1)
    rs.register_trade_close(-2.5, day1)
    assert rs.consecutive_losses == 2

    rs.roll_day_if_needed(day2)
    assert rs.consecutive_losses == 0


def test_daily_loss_limit_uses_start_of_day_equity():
    rs = RiskState()
    t = pd.Timestamp("2023-01-02 10:00", tz="UTC")
    rs.roll_day_if_needed(t)
    start_equity = rs.start_of_day_equity_aed
    limit = start_equity * config.MAX_DAILY_LOSS_PCT

    rs.register_trade_open(t)
    rs.register_trade_close(-limit / 2, t)
    assert rs.daily_loss_limit_hit() is False

    rs.register_trade_open(t)
    rs.register_trade_close(-limit / 2 - 0.01, t)
    assert rs.daily_loss_limit_hit() is True

    can_trade, reason = rs.can_open_trade(t)
    assert can_trade is False
    assert reason == "NO_TRADE_RISK_GATE_DAILY_LOSS"


def test_max_trades_per_day_enforced():
    rs = RiskState()
    t = pd.Timestamp("2023-01-02 10:00", tz="UTC")
    for _ in range(config.MAX_TRADES_PER_DAY):
        can_trade, _ = rs.can_open_trade(t)
        assert can_trade is True
        rs.register_trade_open(t)
        rs.register_trade_close(0.01, t)  # tiny win, keeps consecutive-loss gate open

    can_trade, reason = rs.can_open_trade(t)
    assert can_trade is False
    assert reason == "NO_TRADE_RISK_GATE_MAX_TRADES_PER_DAY"


def test_max_simultaneous_positions_enforced():
    rs = RiskState()
    t = pd.Timestamp("2023-01-02 10:00", tz="UTC")
    rs.register_trade_open(t)  # one open position, never closed
    can_trade, reason = rs.can_open_trade(t)
    assert can_trade is False
    assert reason == "NO_TRADE_RISK_GATE_MAX_SIMULTANEOUS_POSITIONS"
