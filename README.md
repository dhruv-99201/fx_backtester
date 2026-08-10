# V1 EUR/USD Price/Structure Backtester

Implements the V0.2-locked rulebook only:
4H regime → 1H bias → 15M liquidity sweep → 15M BOS/CHOCH → 5M retest → entry at
next 5M open → structural stop → nearest already-confirmed opposing pool as target
(min 1:2 R:R) → conservative spread/slippage cost model → risk gates (0.5% risk,
2% daily loss, 2 consecutive losses, 3 trades/day, 1 simultaneous position) →
theoretical position sizing (AED 500 account, AED/USD peg) → full trade + no-trade
logging.

**Explicitly excluded, per scope lock:** RSI, MACD, footprint/order-flow, scoring,
session filtering, news filtering, machine learning, multi-pair ranking.

## Running

```bash
pip install -r requirements.txt

# Run unit tests (structure/lookahead/sizing/risk/ambiguity correctness)
python3 -m pytest tests/ -v

# Run the demo backtest (SYNTHETIC DATA ONLY — see below)
python3 main.py --demo
```

## ⚠️ Data source — read before trusting any output number

`main.py --demo` runs against `fx_backtester/synthetic_data.py`, which generates a
**fake random walk**, not real EUR/USD history. It exists only to prove the full
pipeline — aggregation, regime/bias, structure, liquidity, retest, entry, costs,
sizing, risk gates, logging — executes correctly end-to-end and produces
well-formed, diagnosable output. **No expectancy conclusion should be drawn from a
demo run.** The 44.7% win rate / 0.26R expectancy / etc. shown in a demo run are
artifacts of a random walk, not a market edge.

To run real V1 research:
1. Obtain a Dukascopy EUR/USD tick (or 1-minute) export, ≥2–3 years, per V0.2
   Section 5.
2. Implement `load_real_5m_data()` in `main.py` to parse it into a 5M OHLC
   DataFrame, UTC-indexed, with a `close_time` column — see the docstring there
   for the exact expected shape.
3. Run `python3 main.py` (without `--demo`).
4. Split chronologically per the V0.1 Part E test plan (training / validation /
   held-out) before drawing any conclusions — this backtester does not currently
   auto-split; that's a deliberate next step, not an oversight, so you can decide
   the split boundaries explicitly.

## ⚠️ Performance note

The current implementation favors correctness and readability (explicit,
auditable loops) over speed. On a 60-day synthetic run it takes ~40 seconds;
a full 2–3 year run at this un-optimized pace would be impractically slow.
Before running real multi-year research, the sweep-detection and equal-level
clustering loops (currently O(bars × pools)) should be vectorized or indexed —
flagged here as a known next engineering step, not solved in this version, since
correctness came first per V0.1 §48 ("simplest system that survives testing"
before optimization).

## Anti-lookahead guarantees (tested in `tests/test_lookahead.py`)

- Swings are only visible after their `confirmed_at` timestamp (close of the Nth
  bar to their right).
- BOS/CHOCH at bar *i* only reference swings confirmed strictly before bar *i*
  opens.
- All HTF (4H/1H) lookups use only bar **close times** ≤ the query time — a
  still-forming bar is never used.
- ATR/ADX/EMA use only backward rolling/ewm windows (verified identical whether
  computed on the full series or a truncated prefix).
- Liquidity pool targets are filtered to `confirmed_at ≤ entry_time` before
  target selection.
- Entry always fills at the **next** bar's open, never the signal bar's own
  close.

## Output

`output/trades.csv` — every realized trade with entry/stop/target/R:R/result-in-R/
MFE/MAE/regime/exit reason, per V0.2 Section 8.

`output/no_trades.csv` — every rejected setup with a reason code (retest timeout,
insufficient R:R, risk-gate name, below-research-lot-floor), so filter
looseness/strictness can be diagnosed directly from the log rather than guessed at.
