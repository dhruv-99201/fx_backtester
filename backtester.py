"""
Orchestrates the full V1 pipeline exactly per the approved specification:

  4H regime -> 1H bias -> 15M liquidity sweep -> 15M BOS/CHOCH (structure confirm)
  -> 5M retest -> entry at next 5M open -> structural stop -> nearest confirmed
  opposing pool as target (min 1:2 RR) -> cost model -> risk gates -> sizing
  -> simulate to TP/SL -> log.

No RSI/MACD/footprint/scoring/session-filter/news-filter/ML/multi-pair ranking.
"""
import pandas as pd
from dataclasses import dataclass

from . import config
from . import regime as regime_mod
from . import structure as structure_mod
from . import liquidity as liquidity_mod
from . import displacement as displacement_mod
from . import retest as retest_mod
from . import costs
from . import sizing
from .risk_manager import RiskState
from .trade_logger import TradeLogger


@dataclass
class Setup:
    direction: str
    sweep_event: object
    structure_event: object
    structure_confirmed_time: pd.Timestamp
    invalidation_level: float  # sweep extreme -> becomes the stop reference


def build_setups(df_15m: pd.DataFrame, swings, bos_choch_events,
                  regime_4h, times_4h, regime_1h, times_1h,
                  pools_all) -> list:
    sweeps = liquidity_mod.detect_sweeps(df_15m, pools_all)
    setups = []

    events_sorted = sorted(bos_choch_events, key=lambda e: e.time)

    for sweep in sweeps:
        bias = regime_mod.htf_bias_as_of(regime_4h, times_4h, regime_1h, times_1h, sweep.time)
        if bias is None:
            continue
        if (bias == "BULLISH" and sweep.direction != "BULLISH") or \
           (bias == "BEARISH" and sweep.direction != "BEARISH"):
            continue

        sweep_pos_matches = df_15m.index[df_15m["close_time"] == sweep.time]
        if len(sweep_pos_matches) == 0:
            continue
        sweep_pos = df_15m.index.get_loc(sweep_pos_matches[0])

        max_pos = min(sweep_pos + config.DISPLACEMENT_WINDOW_BARS_15M, len(df_15m) - 1)
        window_end_time = df_15m["close_time"].iloc[max_pos]

        candidate_struct = None
        for ev in events_sorted:
            if ev.direction != sweep.direction:
                continue
            if sweep.time <= ev.time <= window_end_time:
                candidate_struct = ev
                break

        if candidate_struct is None:
            continue

        setups.append(Setup(
            direction=sweep.direction,
            sweep_event=sweep,
            structure_event=candidate_struct,
            structure_confirmed_time=candidate_struct.time,
            invalidation_level=sweep.sweep_extreme,
        ))

    return setups


def run_backtest(timeframes: dict, output_dir: str = "/home/claude/fx_backtester/output"):
    df_4h, df_1h, df_15m, df_5m = timeframes["4H"], timeframes["1H"], timeframes["15M"], timeframes["5M"]

    regime_4h = regime_mod.classify_regime(df_4h)
    regime_1h = regime_mod.classify_regime(df_1h)
    times_4h = df_4h["close_time"]
    times_1h = df_1h["close_time"]

    swings_15m = structure_mod.detect_swings(df_15m, config.SWING_N)
    bos_choch_events = structure_mod.detect_bos_choch(df_15m, swings_15m, df_15m["atr"])

    daily_pools = liquidity_mod.daily_prev_levels(df_1h)
    weekly_pools = liquidity_mod.weekly_prev_levels(df_1h)
    swing_pools_ = liquidity_mod.swing_pools(swings_15m)

    atr_lookup = df_15m["atr"]
    close_times_15m = df_15m["close_time"]

    def atr_at_time(t):
        idx = close_times_15m[close_times_15m <= t]
        if idx.empty:
            return None
        return atr_lookup.loc[idx.index[-1]]

    equal_pools = liquidity_mod.equal_level_pools(swings_15m, atr_at_time)
    pools_all = daily_pools + weekly_pools + swing_pools_ + equal_pools

    setups = build_setups(df_15m, swings_15m, bos_choch_events,
                           regime_4h, times_4h, regime_1h, times_1h, pools_all)

    risk_state = RiskState()
    logger = TradeLogger(f"{output_dir}/trades.csv", f"{output_dir}/no_trades.csv")

    df_5m_close_times = df_5m["close_time"]

    for setup in setups:
        candidates = df_5m.index[df_5m_close_times >= setup.structure_confirmed_time]
        if len(candidates) == 0:
            continue
        start_pos = df_5m.index.get_loc(candidates[0])

        retest_pos = retest_mod.find_retest_entry(
            df_5m, df_5m["atr"], start_pos,
            structural_level=setup.structure_event.level,
            direction=setup.direction,
            invalidation_level=setup.invalidation_level,
        )

        dt_label = setup.structure_confirmed_time.isoformat()

        if retest_pos is None:
            logger.log_no_trade({
                "datetime_utc": dt_label, "pair": "EURUSD",
                "direction_attempted": setup.direction,
                "reason_code": "NO_TRADE_RETEST_TIMEOUT_OR_INVALIDATED",
            })
            continue

        entry_pos = retest_pos + 1
        if entry_pos >= len(df_5m):
            continue

        raw_entry = df_5m["open"].iloc[entry_pos]
        entry_time = df_5m.index[entry_pos]
        entry = costs.entry_price_with_spread(raw_entry, setup.direction)

        stop = setup.invalidation_level

        known_pools = liquidity_mod.pools_known_as_of(pools_all, entry_time)
        target_side = liquidity_mod.PoolSide.BUY_SIDE if setup.direction == "BULLISH" else liquidity_mod.PoolSide.SELL_SIDE
        opposing = [p for p in known_pools if p.side == target_side]

        if setup.direction == "BULLISH":
            opposing = [p for p in opposing if p.price > entry]
            opposing.sort(key=lambda p: p.price - entry)
        else:
            opposing = [p for p in opposing if p.price < entry]
            opposing.sort(key=lambda p: entry - p.price)

        chosen_target = None
        rr = None
        for pool in opposing:
            risk_dist = abs(entry - stop)
            reward_dist = abs(pool.price - entry)
            if risk_dist <= 0:
                continue
            candidate_rr = reward_dist / risk_dist
            if candidate_rr >= config.MIN_RR:
                chosen_target = pool
                rr = candidate_rr
                break

        if chosen_target is None:
            logger.log_no_trade({
                "datetime_utc": entry_time.isoformat(), "pair": "EURUSD",
                "direction_attempted": setup.direction,
                "reason_code": "NO_TRADE_INSUFFICIENT_RR",
            })
            continue

        can_trade, reason = risk_state.can_open_trade(entry_time)
        if not can_trade:
            logger.log_no_trade({
                "datetime_utc": entry_time.isoformat(), "pair": "EURUSD",
                "direction_attempted": setup.direction, "reason_code": reason,
            })
            continue

        size_result = sizing.calculate_position_size(risk_state.equity_aed, entry, stop)
        if not size_result.ok:
            logger.log_no_trade({
                "datetime_utc": entry_time.isoformat(), "pair": "EURUSD",
                "direction_attempted": setup.direction, "reason_code": size_result.reason,
            })
            continue

        result = simulate_trade(df_5m, entry_pos, entry, stop, chosen_target.price, setup.direction)

        risk_state.register_trade_open(entry_time)
        pnl_usd = result["pnl_pips"] * size_result.lots * config.PIP_VALUE_PER_STANDARD_LOT_USD
        pnl_aed = pnl_usd * config.AED_USD_RATE
        risk_state.register_trade_close(pnl_aed, result["exit_time"])

        regime_now = "UNKNOWN"
        valid_1h_times = times_1h[times_1h <= entry_time]
        if not valid_1h_times.empty:
            regime_now = regime_1h.loc[valid_1h_times.index[-1]]

        logger.log_trade({
            "datetime_utc": entry_time.isoformat(), "pair": "EURUSD",
            "direction": setup.direction,
            "htf_bias": setup.direction,
            "liquidity_type": setup.sweep_event.pool.source,
            "sweep_price": setup.sweep_event.sweep_extreme,
            "structure_event": f"{setup.structure_event.kind}@{setup.structure_event.level}",
            "entry": entry, "stop": stop, "target": chosen_target.price, "rr": round(rr, 3),
            "result_r": round(result["result_r"], 3),
            "mfe_r": round(result["mfe_r"], 3),
            "mae_r": round(result["mae_r"], 3),
            "regime": regime_now,
            "exit_reason": result["exit_reason"],
            "lots": round(size_result.lots, 5),
            "pnl_aed": round(pnl_aed, 4),
        })

    return risk_state


def simulate_trade(df_5m, entry_pos, entry, stop, target, direction, max_bars=2000):
    risk_dist = abs(entry - stop)
    mfe_r = 0.0
    mae_r = 0.0
    n = len(df_5m)
    end = min(entry_pos + max_bars, n)

    for pos in range(entry_pos, end):
        high_ = df_5m["high"].iloc[pos]
        low_ = df_5m["low"].iloc[pos]
        close_time = df_5m["close_time"].iloc[pos]

        if direction == "BULLISH":
            fav = (high_ - entry) / risk_dist
            adv = (entry - low_) / risk_dist
            hit_sl = low_ <= stop
            hit_tp = high_ >= target
        else:
            fav = (entry - low_) / risk_dist
            adv = (high_ - entry) / risk_dist
            hit_sl = high_ >= stop
            hit_tp = low_ <= target

        mfe_r = max(mfe_r, fav)
        mae_r = max(mae_r, adv)

        if hit_sl and hit_tp:
            exit_price = costs.apply_stop_slippage(stop, direction)
            exit_price_net = costs.exit_price_with_spread(exit_price, direction)
            pnl_pips = _pips(entry, exit_price_net, direction)
            return {
                "exit_reason": "AMBIGUOUS_SAME_BAR_SL_TP", "exit_time": close_time,
                "pnl_pips": pnl_pips, "result_r": pnl_pips_to_r(pnl_pips, entry, stop, direction),
                "mfe_r": mfe_r, "mae_r": mae_r,
            }
        if hit_sl:
            exit_price = costs.apply_stop_slippage(stop, direction)
            exit_price_net = costs.exit_price_with_spread(exit_price, direction)
            pnl_pips = _pips(entry, exit_price_net, direction)
            return {
                "exit_reason": "SL", "exit_time": close_time,
                "pnl_pips": pnl_pips, "result_r": pnl_pips_to_r(pnl_pips, entry, stop, direction),
                "mfe_r": mfe_r, "mae_r": mae_r,
            }
        if hit_tp:
            exit_price_net = costs.exit_price_with_spread(target, direction)
            pnl_pips = _pips(entry, exit_price_net, direction)
            return {
                "exit_reason": "TP", "exit_time": close_time,
                "pnl_pips": pnl_pips, "result_r": pnl_pips_to_r(pnl_pips, entry, stop, direction),
                "mfe_r": mfe_r, "mae_r": mae_r,
            }

    last_close = df_5m["close"].iloc[end - 1]
    exit_price_net = costs.exit_price_with_spread(last_close, direction)
    pnl_pips = _pips(entry, exit_price_net, direction)
    return {
        "exit_reason": "UNRESOLVED_END_OF_DATA", "exit_time": df_5m["close_time"].iloc[end - 1],
        "pnl_pips": pnl_pips, "result_r": pnl_pips_to_r(pnl_pips, entry, stop, direction),
        "mfe_r": mfe_r, "mae_r": mae_r,
    }


def _pips(entry, exit_price, direction):
    diff = (exit_price - entry) if direction == "BULLISH" else (entry - exit_price)
    return diff / config.PIP_SIZE


def pnl_pips_to_r(pnl_pips, entry, stop, direction):
    risk_pips = abs(entry - stop) / config.PIP_SIZE
    if risk_pips == 0:
        return 0.0
    return pnl_pips / risk_pips
