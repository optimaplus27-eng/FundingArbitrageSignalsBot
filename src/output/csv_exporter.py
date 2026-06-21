"""CSV export for arbitrage signals."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

from src.data.funding_time import format_time_to_funding
from src.data.models import ArbitrageSignal

CSV_COLUMNS = [
    "symbol",
    "leg_long_exchange",
    "leg_short_exchange",
    "funding_rate_long",
    "funding_rate_short",
    "spread_fund",
    "net_profit",
    "pnl_pct",
    "capital",
    "total_commissions",
    "liquidity_score",
    "funding_interval_minutes",
    "long_funding_in",
    "short_funding_in",
    "next_funding_long_time",
    "next_funding_short_time",
    "created_at",
]


class CsvExporter:
    """Write signals to CSV files."""

    def __init__(self, output_dir: str | Path = "data/signals", filename: str = "current.csv") -> None:
        self.output_dir = Path(output_dir)
        self.filename = filename
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export(self, signals: list[ArbitrageSignal]) -> Path:
        """Export signals to CSV file (overwrites existing).

        Args:
            signals: Validated signals to persist.

        Returns:
            Path to the written CSV file.
        """
        path = self.output_dir / self.filename
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            for signal in signals:
                row = signal.model_dump_serializable()
                row["long_funding_in"] = format_time_to_funding(
                    signal.next_funding_long_time
                )
                row["short_funding_in"] = format_time_to_funding(
                    signal.next_funding_short_time
                )
                writer.writerow({col: row.get(col, "") for col in CSV_COLUMNS})
        return path