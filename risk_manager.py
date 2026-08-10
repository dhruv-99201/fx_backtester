"""
Implements V0.2 Section 1 exactly:
- Consecutive losses: realized losses only, resets on a win, resets at 00:00 UTC.
  Breakeven trades neither increment nor reset it.
- Daily loss limit: 2% of START-OF-DAY equity (fixed at 00:00 UTC), realized only.
- Max 3 trades/day, max 1 simultaneous open position.
"""
from dataclasses import dataclass, field
import pandas as pd
from . import config


@dataclass
class RiskState:
    equity_aed: float = config.STARTING_EQUITY_AED
    start_of_day_equity_aed: float = config.STARTING_EQUITY_AED
    current_day: object = None
    consecutive_losses: int = 0
    trades_today: int = 0
    realized_loss_today_aed: float = 0.0
    open_positions: int = 0

    def roll_day_if_needed(self, current_time: pd.Timestamp):
        day = current_time.date()
        if self.current_day is None:
            self.current_day = day
            self.start_of_day_equity_aed = self.equity_aed
            return
        if day != self.current_day:
            self.current_day = day
            self.start_of_day_equity_aed = self.equity_aed
            self.consecutive_losses = 0
            self.trades_today = 0
            self.realized_loss_today_aed = 0.0

    def daily_loss_limit_hit(self) -> bool:
        limit = self.start_of_day_equity_aed * config.MAX_DAILY_LOSS_PCT
        return self.realized_loss_today_aed >= limit

    def consecutive_loss_limit_hit(self) -> bool:
        return self.consecutive_losses >= config.MAX_CONSECUTIVE_LOSSES

    def trade_count_limit_hit(self) -> bool:
        return self.trades_today >= config.MAX_TRADES_PER_DAY

    def position_limit_hit(self) -> bool:
        return self.open_positions >= config.MAX_SIMULTANEOUS_POSITIONS

    def can_open_trade(self, current_time: pd.Timestamp):
        self.roll_day_if_needed(current_time)
        if self.daily_loss_limit_hit():
            return False, "NO_TRADE_RISK_GATE_DAILY_LOSS"
        if self.consecutive_loss_limit_hit():
            return False, "NO_TRADE_RISK_GATE_CONSECUTIVE_LOSSES"
        if self.trade_count_limit_hit():
            return False, "NO_TRADE_RISK_GATE_MAX_TRADES_PER_DAY"
        if self.position_limit_hit():
            return False, "NO_TRADE_RISK_GATE_MAX_SIMULTANEOUS_POSITIONS"
        return True, "OK"

    def register_trade_open(self, current_time: pd.Timestamp):
        self.roll_day_if_needed(current_time)
        self.trades_today += 1
        self.open_positions += 1

    def register_trade_close(self, pnl_aed: float, current_time: pd.Timestamp):
        self.roll_day_if_needed(current_time)
        self.open_positions = max(0, self.open_positions - 1)
        self.equity_aed += pnl_aed

        if pnl_aed < 0:
            self.consecutive_losses += 1
            self.realized_loss_today_aed += abs(pnl_aed)
        elif pnl_aed > 0:
            self.consecutive_losses = 0
        # breakeven (pnl_aed == 0): no change to consecutive_losses, per V0.2 Section 1
