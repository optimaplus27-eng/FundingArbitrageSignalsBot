#!/usr/bin/env python3
"""Test CSV export."""

import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.output.csv_exporter import CsvExporter
from src.data.models import ArbitrageSignal


def test_csv_export():
    """Test CSV export functionality."""
    # Create test signals
    now = datetime.now(timezone.utc)
    test_signals = [
        ArbitrageSignal(
            symbol="BTC/USDT",
            leg_long_exchange="bybit",
            leg_short_exchange="binance",
            funding_rate_long=0.0001,
            funding_rate_short=-0.0002,
            spread_fund=0.0003,
            net_profit=30.0,
            pnl_pct=0.15,
            capital=20000.0,
            total_commissions=4.0,
            liquidity_score=0.85,
            source_status={"bybit": "active", "binance": "active"},
            funding_interval_minutes=480,
            next_funding_long_time=now + timedelta(hours=7, minutes=50),
            next_funding_short_time=now + timedelta(hours=7, minutes=55),
        ),
        ArbitrageSignal(
            symbol="ETH/USDT",
            leg_long_exchange="binance",
            leg_short_exchange="okx",
            funding_rate_long=0.00015,
            funding_rate_short=0.00008,
            spread_fund=0.00007,
            net_profit=14.0,
            pnl_pct=0.07,
            capital=20000.0,
            total_commissions=4.0,
            liquidity_score=0.72,
            source_status={"binance": "active", "okx": "active"},
            funding_interval_minutes=480,
            next_funding_long_time=now + timedelta(hours=7, minutes=45),
            next_funding_short_time=now + timedelta(hours=8, minutes=5),
        ),
    ]
    
    # Export to CSV
    exporter = CsvExporter()
    path = exporter.export(test_signals)
    
    print(f"OK: CSV exported to {path}")
    print(f"File exists: {path.exists()}")
    
    # Read and display contents
    if path.exists():
        content = path.read_text(encoding="utf-8")
        print("\nCSV Contents:")
        print("-" * 60)
        print(content)
        print("-" * 60)
        
        # Count lines
        lines = content.strip().split("\n")
        print(f"Total lines: {len(lines)} (header + {len(lines)-1} signals)")


if __name__ == "__main__":
    test_csv_export()
