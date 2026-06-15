"""Tests for output formatters and CSV export."""

from datetime import datetime, timezone
from pathlib import Path

from src.data.models import ArbitrageSignal
from src.output.csv_exporter import CsvExporter
from src.output.telegram_notifier import format_signal_message, format_batch_message


def _signal() -> ArbitrageSignal:
    return ArbitrageSignal(
        symbol="BTC/USDT",
        leg_long_exchange="binance",
        leg_short_exchange="bybit",
        funding_rate_long=0.0001,
        funding_rate_short=0.0005,
        spread_fund=0.0004,
        net_profit=42.0,
        pnl_pct=0.21,
        capital=20000.0,
        total_commissions=8.0,
        liquidity_score=1.2,
        source_status={"binance": "GREEN", "bybit": "YELLOW"},
        created_at=datetime(2026, 5, 31, tzinfo=timezone.utc),
    )


def test_telegram_message_contains_required_fields() -> None:
    text = format_signal_message(_signal())
    assert "📊" in text
    assert "42 USDT" in text
    assert "ROI" in text
    assert "🟢" in text or "binance" in text
    assert "coinglass.com" in text


def test_batch_message_header() -> None:
    text = format_batch_message([_signal()])
    assert "Funding Arbitrage Signals" in text


def test_csv_exporter_writes_file(tmp_path: Path) -> None:
    exporter = CsvExporter(tmp_path)
    path = exporter.export([_signal()])
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert "BTC/USDT" in content
    assert "net_profit" in content