"""
V0.2 locked parameters. All values here are STARTING HYPOTHESES (per V0.2 Section 3),
not optimized. Do not tune against the held-out test split.
"""

# --- Structure engine ---
SWING_N = 5                      # bars each side for fractal swing confirmation
BOS_ATR_BUFFER = 0.1             # close must exceed swing by this x ATR

# --- Displacement engine ---
DISPLACEMENT_ATR_MULT = 1.5      # body size >= this x ATR
DISPLACEMENT_CLOSE_LOCATION = 0.2  # close must be in outer 20% of bar range
DISPLACEMENT_WINDOW_BARS_15M = 3   # must occur within N 15M bars of the sweep

# --- Liquidity engine ---
SWEEP_RECLAIM_BARS = 2           # bars allowed to reclaim the swept level
EQUAL_LEVEL_TOLERANCE_ATR = 0.1  # tolerance for clustering "equal" highs/lows

# --- Retest engine ---
RETEST_ATR_MULT = 0.25           # must return within this x ATR of broken level
RETEST_WINDOW_BARS_5M = 10       # bars allowed (5M) to retest after structure confirm

# --- Regime engine ---
ADX_TREND_THRESHOLD = 25
ADX_RANGE_THRESHOLD = 20
ADX_PERIOD = 14
ATR_PERIOD = 14
EMA_FAST = 20
EMA_SLOW = 50

# --- Key zone engine ---
KEY_ZONE_ATR_MULT = 0.15

# --- Risk / reward ---
MIN_RR = 2.0

# --- Risk management (V0.2 Section 1 — LOCKED, not tunable) ---
RISK_PCT_PER_TRADE = 0.005       # 0.5%
MAX_DAILY_LOSS_PCT = 0.02        # 2% of start-of-day equity, realized only
MAX_CONSECUTIVE_LOSSES = 2
MAX_TRADES_PER_DAY = 3
MAX_SIMULTANEOUS_POSITIONS = 1

# --- Account / instrument ---
STARTING_EQUITY_AED = 500.0
AED_USD_RATE = 3.6725            # fixed peg, config constant
STANDARD_LOT_UNITS = 100_000
PIP_SIZE = 0.0001                # EUR/USD
PIP_VALUE_PER_STANDARD_LOT_USD = 10.0
RESEARCH_MIN_LOT_FLOOR = 0.001   # theoretical nano-lot floor, NOT broker-confirmed

# --- Cost model (V1 research assumptions — explicitly NOT broker-confirmed) ---
SPREAD_PIPS = 1.5                # conservative, applied half on each side
SLIPPAGE_PIPS_ON_STOP = 0.2      # applied adversely on stop-loss fills only

# --- Weekend gap handling ---
WEEKEND_GAP_START_UTC = (4, 21, 0)   # Friday 21:00 UTC (weekday=4)
WEEKEND_GAP_END_UTC = (6, 21, 0)     # Sunday 21:00 UTC (weekday=6)
