"""
V1 Backtester entry point.

IMPORTANT: By default this runs against fx_backtester/synthetic_data.py, which is
FAKE random-walk data used only to prove the pipeline executes end-to-end and
produces well-formed logs. It is NOT a real expectancy result.

To run real research, replace load_real_5m_data() below with a loader that reads
an actual Dukascopy EUR/USD export (tick or 1-minute, resampled to 5M with UTC
timestamps) and pass that DataFrame into data_pipeline.build_all_timeframes().
"""
import sys
import pandas as pd

from fx_backtester.data_pipeline import build_all_timeframes
from fx_backtester.backtester import run_backtest
from fx_backtester.synthetic_data import generate_fake_5m_series


def load_real_5m_data():
    """
    Placeholder. Point this at a real Dukascopy CSV export, e.g.:

        df = pd.read_csv("dukascopy_eurusd_ticks.csv", parse_dates=["timestamp"])
        df = df.set_index("timestamp").tz_convert("UTC")
        df_5m = df["price"].resample("5min").ohlc().dropna()
        df_5m["close_time"] = df_5m.index + pd.Timedelta(minutes=5)
        return df_5m

    Raises until wired up, so nobody accidentally treats a synthetic run as real.
    """
    raise NotImplementedError(
        "No real Dukascopy data source is wired up yet. "
        "Run with --demo to use synthetic data for pipeline verification only."
    )


def summarize(trades_csv_path: str):
    df = pd.read_csv(trades_csv_path)
    if df.empty:
        print("No trades were generated. This can be a valid result (see V0.1 §48) "
              "or a sign filters are too strict -- check no_trades.csv reason codes.")
        return

    wins = df[df["result_r"] > 0]
    losses = df[df["result_r"] < 0]
    breakeven = df[df["result_r"] == 0]

    win_rate = len(wins) / len(df) if len(df) else 0
    avg_win_r = wins["result_r"].mean() if len(wins) else 0
    avg_loss_r = losses["result_r"].mean() if len(losses) else 0
    expectancy_r = df["result_r"].mean()
    gross_win = wins["result_r"].sum()
    gross_loss = abs(losses["result_r"].sum())
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else float("inf")

    equity_curve = df["pnl_aed"].cumsum()
    running_max = equity_curve.cummax()
    drawdown = equity_curve - running_max
    max_dd = drawdown.min()

    print("=" * 60)
    print("V1 BACKTEST SUMMARY")
    print("=" * 60)
    print(f"Total trades:         {len(df)}")
    print(f"Wins / Losses / BE:   {len(wins)} / {len(losses)} / {len(breakeven)}")
    print(f"Win rate:             {win_rate:.1%}")
    print(f"Avg win (R):          {avg_win_r:.2f}")
    print(f"Avg loss (R):         {avg_loss_r:.2f}")
    print(f"Expectancy (R/trade): {expectancy_r:.3f}")
    print(f"Profit factor:        {profit_factor:.2f}")
    print(f"Max drawdown (AED):   {max_dd:.2f}")
    print(f"Net P&L (AED):        {df['pnl_aed'].sum():.2f}")
    print("=" * 60)
    print("By exit reason:")
    print(df["exit_reason"].value_counts().to_string())


if __name__ == "__main__":
    demo_mode = "--demo" in sys.argv

    if demo_mode:
        print("Running in DEMO mode with SYNTHETIC (fake, random-walk) data.")
        print("This proves the pipeline runs end-to-end. It is NOT a real expectancy result.\n")
        df_5m = generate_fake_5m_series(periods_days=60, seed=11)
    else:
        df_5m = load_real_5m_data()

    timeframes = build_all_timeframes(df_5m)
    risk_state = run_backtest(timeframes, output_dir="/home/claude/fx_backtester/output")

    summarize("/home/claude/fx_backtester/output/trades.csv")
    print(f"\nFinal theoretical equity: AED {risk_state.equity_aed:.2f}")
    print("Full logs: output/trades.csv and output/no_trades.csv")
