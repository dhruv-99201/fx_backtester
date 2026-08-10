import csv
import os


TRADE_FIELDS = [
    "datetime_utc", "pair", "direction", "htf_bias", "liquidity_type",
    "sweep_price", "structure_event", "entry", "stop", "target", "rr",
    "result_r", "mfe_r", "mae_r", "regime", "exit_reason", "lots", "pnl_aed",
]

NO_TRADE_FIELDS = [
    "datetime_utc", "pair", "direction_attempted", "reason_code",
]


class TradeLogger:
    def __init__(self, trade_csv_path: str, no_trade_csv_path: str):
        self.trade_csv_path = trade_csv_path
        self.no_trade_csv_path = no_trade_csv_path
        self._init_csv(trade_csv_path, TRADE_FIELDS)
        self._init_csv(no_trade_csv_path, NO_TRADE_FIELDS)

    @staticmethod
    def _init_csv(path, fields):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()

    def log_trade(self, row: dict):
        with open(self.trade_csv_path, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=TRADE_FIELDS)
            writer.writerow(row)

    def log_no_trade(self, row: dict):
        with open(self.no_trade_csv_path, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=NO_TRADE_FIELDS)
            writer.writerow(row)
