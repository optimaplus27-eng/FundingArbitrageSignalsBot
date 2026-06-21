"""Tests for Home signal pipeline: generate all → filter → sort → top_n."""

from datetime import datetime, timezone, timedelta

from src.core.signal_filters import (
    TOP_N_ALL,
    prepare_home_display_signals,
    prepare_home_filtered_signals,
    slice_for_display,
)
from src.output.csv_exporter import CsvExporter
from src.data.models import ArbitrageSignal


def _signal(
    symbol: str,
    pnl_pct: float,
    next_funding_minutes: int,
) -> ArbitrageSignal:
    now = datetime.now(timezone.utc)
    return ArbitrageSignal(
        symbol=symbol,
        leg_long_exchange="binance",
        leg_short_exchange="bybit",
        funding_rate_long=0.0001,
        funding_rate_short=0.0005,
        spread_fund=0.0004,
        net_profit=pnl_pct * 100,
        pnl_pct=pnl_pct,
        capital=10000.0,
        total_commissions=10.0,
        liquidity_score=0.5,
        source_status={},
        funding_interval_minutes=480,
        next_funding_long_time=now + timedelta(minutes=next_funding_minutes),
        next_funding_short_time=now + timedelta(minutes=next_funding_minutes + 5),
    )


def test_pipeline_filter_before_top_n() -> None:
    """Filtered pool can exceed top_n; display is capped."""
    signals = [
        _signal("BTC/USDT", pnl_pct=2.0, next_funding_minutes=30),
        _signal("ETH/USDT", pnl_pct=1.8, next_funding_minutes=40),
        _signal("SOL/USDT", pnl_pct=1.5, next_funding_minutes=50),
        _signal("XRP/USDT", pnl_pct=1.2, next_funding_minutes=60),
        _signal("DOGE/USDT", pnl_pct=-0.5, next_funding_minutes=20),
    ]
    display = prepare_home_display_signals(
        signals,
        top_n=2,
        require_positive_pnl=True,
        funding_time_filter="All signals",
    )
    assert len(display) == 2
    assert display[0].symbol == "BTC/USDT"
    assert display[1].symbol == "ETH/USDT"


def test_pipeline_funding_filter_then_sort() -> None:
    """Within 1h filter leaves fewer signals; sort prioritizes nearest funding."""
    now = datetime.now(timezone.utc)
    signals = [
        _signal("BTC/USDT", pnl_pct=2.0, next_funding_minutes=90),
        _signal("ETH/USDT", pnl_pct=1.0, next_funding_minutes=30),
        _signal("SOL/USDT", pnl_pct=3.0, next_funding_minutes=45),
    ]
    display = prepare_home_display_signals(
        signals,
        top_n=10,
        require_positive_pnl=True,
        funding_time_filter="1h",
        now=now,
    )
    assert len(display) == 2
    assert display[0].symbol == "ETH/USDT"
    assert display[1].symbol == "SOL/USDT"


def test_pipeline_more_filtered_than_top_n() -> None:
    """Five positive signals with top_n=3 returns exactly three."""
    signals = [
        _signal(f"SYM{i}/USDT", pnl_pct=float(i), next_funding_minutes=30 + i * 5)
        for i in range(1, 6)
    ]
    display = prepare_home_display_signals(
        signals,
        top_n=3,
        require_positive_pnl=True,
        funding_time_filter="All signals",
    )
    assert len(display) == 3


def test_filtered_signals_exceed_display_top_n() -> None:
    signals = [
        _signal(f"SYM{i}/USDT", pnl_pct=float(i), next_funding_minutes=30)
        for i in range(1, 6)
    ]
    filtered = prepare_home_filtered_signals(signals, require_positive_pnl=True)
    display = prepare_home_display_signals(signals, top_n=2, require_positive_pnl=True)
    assert len(filtered) == 5
    assert len(display) == 2


def test_top_n_all_shows_full_filtered_list() -> None:
    signals = [
        _signal(f"SYM{i}/USDT", pnl_pct=float(i), next_funding_minutes=30)
        for i in range(1, 6)
    ]
    display = prepare_home_display_signals(
        signals,
        top_n=TOP_N_ALL,
        require_positive_pnl=True,
    )
    assert len(display) == 5


def test_slice_for_display_top_n_zero() -> None:
    signals = [_signal("BTC/USDT", 1.0, 30), _signal("ETH/USDT", 2.0, 40)]
    assert len(slice_for_display(signals, TOP_N_ALL)) == 2
    assert len(slice_for_display(signals, 1)) == 1


def test_csv_exporter_writes_all_filtered_signals(tmp_path) -> None:
    signals = [
        _signal(f"SYM{i}/USDT", pnl_pct=float(i), next_funding_minutes=30)
        for i in range(1, 5)
    ]
    filtered = prepare_home_filtered_signals(signals, require_positive_pnl=True)
    path = CsvExporter(tmp_path).export(filtered)
    content = path.read_text(encoding="utf-8")
    assert content.count("/USDT") == 4
    assert "net_profit" in content
    assert "long_funding_in" in content
    assert "short_funding_in" in content
