"""Integration tests: fetch → pipeline → filter → CSV/TG output."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from src.core.orchestrator import Orchestrator
from src.core.signal_pipeline import SignalFilterOptions, build_filtered_signals
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import ArbitrageSignal, DataSourceKind, ExchangeConfig, NormalizedFundingData
from src.data.pipeline import calculate_metrics, normalize_and_group, validate_raw_data
from src.output.alerts_config import AlertsConfig
from src.output.csv_exporter import CsvExporter
from src.output.signal_dispatcher import dispatch_signal_alerts
from src.ui.app import AppState
from src.utils.config_manager import AppConfig, ConfigManager, SymbolConfig


def _row(ex_id: str, symbol: str, rate: float, *, minutes_to_funding: int = 60) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "exchange_id": ex_id,
        "symbol": symbol,
        "funding_rate": rate,
        "mark_price": 1000.0,
        "open_interest": 1000.0,
        "volume_24h": 500.0,
        "commission": 0.0,
        "funding_interval_minutes": 480,
        "next_funding_time": now + timedelta(minutes=minutes_to_funding),
    }


def _sample(ex_id: str, symbol: str, rate: float) -> NormalizedFundingData:
    return NormalizedFundingData(
        exchange_id=ex_id,
        symbol=symbol,
        funding_rate=rate,
        mark_price=1000.0,
        open_interest=1000.0,
        volume_24h=500.0,
        source=DataSourceKind.REST,
        fetched_at=datetime(2026, 5, 31, tzinfo=timezone.utc),
    )


def _metrics_from_symbols(symbols: list[str]) -> object:
    rows = []
    for i, symbol in enumerate(symbols):
        spread = 0.0005 * (i + 1)
        rows.append(_row("binance", symbol, 0.0001, minutes_to_funding=30 + i * 10))
        rows.append(_row("bybit", symbol, 0.0001 + spread, minutes_to_funding=35 + i * 10))
    df = validate_raw_data(__import__("pandas").DataFrame(rows))
    df = normalize_and_group(df)
    return calculate_metrics(df)


@pytest.mark.integration
def test_full_pipeline_csv_contains_all_filtered_symbols(tmp_path) -> None:
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    metrics_df = _metrics_from_symbols(symbols)

    filtered = build_filtered_signals(
        metrics_df,
        trade_amount_per_leg=10000.0,
        liquidity_threshold=0.0,
        active_exchange_ids=["binance", "bybit"],
        filter_options=SignalFilterOptions(require_positive_pnl=True),
    )
    assert len(filtered) == 3

    path = CsvExporter(tmp_path).export(filtered)
    content = path.read_text(encoding="utf-8")
    for symbol in symbols:
        assert symbol in content
    assert content.count("\n") == 4  # header + 3 rows


@pytest.mark.integration
@pytest.mark.asyncio
async def test_orchestrator_full_cycle_writes_csv_and_dispatches(tmp_path) -> None:
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    cfg_path = tmp_path / "exchanges.yaml"
    alerts_path = tmp_path / "alerts.yaml"
    alerts_path.write_text(
        "telegram:\n  enabled: true\n  max_signals_per_message: 5\n"
        "email:\n  enabled: false\n"
        "csv:\n  enabled: true\n  output_dir: data/signals\n",
        encoding="utf-8",
    )

    manager = ConfigManager(cfg_path)
    manager.save(
        AppConfig(
            trade_amount_per_leg=10000.0,
            liquidity_threshold=0.0,
            top_n_signals=2,
            symbols=SymbolConfig(manual=symbols, auto=[]),
            notifications={
                "telegram": {
                    "enabled": True,
                    "bot_token": "123456:ABCdefGHIjklMNOpqrsTUVwxyz",
                    "chat_id": "123456789",
                    "notify_types": {"signals": True},
                }
            },
            exchanges=[
                ExchangeConfig(
                    id="binance",
                    name="Binance",
                    enabled=True,
                    priority=["rest"],
                    default_commission=0.0,
                    commission=0.0,
                ),
                ExchangeConfig(
                    id="bybit",
                    name="Bybit",
                    enabled=True,
                    priority=["rest"],
                    default_commission=0.0,
                    commission=0.0,
                ),
            ],
        )
    )

    async def fetch_all_enabled() -> list[NormalizedFundingData]:
        rows = []
        for i, symbol in enumerate(symbols):
            rows.append(_sample("binance", symbol, 0.0001))
            rows.append(_sample("bybit", symbol, 0.0001 + 0.0005 * (i + 1)))
        return rows

    adapter = FallbackAdapter(manager.load().exchanges, rest_fetcher=fetch_all_enabled)
    adapter.fetch_all_enabled = fetch_all_enabled  # type: ignore[method-assign]

    csv_dir = tmp_path / "signals"
    orch = Orchestrator(
        adapter=adapter,
        config_manager=manager,
        app_state=AppState(config=manager.load()),
        alerts=AlertsConfig(csv_enabled=True, csv_output_dir=str(csv_dir)),
    )

    with patch(
        "src.core.orchestrator.dispatch_signal_alerts",
        new_callable=AsyncMock,
    ) as mock_dispatch:
        signals = await orch.run_cycle()

    assert len(signals) == 3
    csv_file = csv_dir / "current.csv"
    assert csv_file.is_file()
    content = csv_file.read_text(encoding="utf-8")
    for symbol in symbols:
        assert symbol in content
    mock_dispatch.assert_awaited_once()
    dispatched = mock_dispatch.await_args.args[0]
    assert len(dispatched) == 3


@pytest.mark.integration
def test_funding_filter_reduces_exported_count(tmp_path) -> None:
    rows = [
        _row("binance", "BTC/USDT", 0.0001, minutes_to_funding=30),
        _row("bybit", "BTC/USDT", 0.0006, minutes_to_funding=35),
        _row("binance", "ETH/USDT", 0.0001, minutes_to_funding=90),
        _row("bybit", "ETH/USDT", 0.0006, minutes_to_funding=95),
        _row("binance", "SOL/USDT", 0.0001, minutes_to_funding=40),
        _row("bybit", "SOL/USDT", 0.0006, minutes_to_funding=45),
    ]
    import pandas as pd

    df = validate_raw_data(pd.DataFrame(rows))
    metrics_df = calculate_metrics(normalize_and_group(df))

    all_filtered = build_filtered_signals(
        metrics_df,
        trade_amount_per_leg=10000.0,
        liquidity_threshold=0.0,
        active_exchange_ids=["binance", "bybit"],
        filter_options=SignalFilterOptions(
            require_positive_pnl=True,
            funding_time_filter="All signals",
        ),
    )
    within_1h = build_filtered_signals(
        metrics_df,
        trade_amount_per_leg=10000.0,
        liquidity_threshold=0.0,
        active_exchange_ids=["binance", "bybit"],
        filter_options=SignalFilterOptions(
            require_positive_pnl=True,
            funding_time_filter="1h",
        ),
    )

    assert len(all_filtered) == 3
    assert len(within_1h) == 2
    assert "ETH/USDT" not in {s.symbol for s in within_1h}

    path = CsvExporter(tmp_path).export(within_1h)
    content = path.read_text(encoding="utf-8")
    assert "BTC/USDT" in content
    assert "SOL/USDT" in content
    assert "ETH/USDT" not in content


@pytest.mark.integration
@pytest.mark.asyncio
async def test_dispatch_filtered_signals_integration() -> None:
    now = datetime.now(timezone.utc)
    signals = [
        ArbitrageSignal(
            symbol="BTC/USDT",
            leg_long_exchange="binance",
            leg_short_exchange="bybit",
            funding_rate_long=0.0001,
            funding_rate_short=0.0005,
            spread_fund=0.0004,
            net_profit=42.0,
            pnl_pct=0.21,
            capital=20000.0,
            total_commissions=0.0,
            liquidity_score=1.0,
            source_status={},
            next_funding_long_time=now + timedelta(minutes=30),
            next_funding_short_time=now + timedelta(minutes=35),
        )
    ]
    cfg = AppConfig(
        notifications={
            "telegram": {
                "enabled": True,
                "bot_token": "123456:ABCdefGHIjklMNOpqrsTUVwxyz",
                "chat_id": "123456789",
                "notify_types": {"signals": True},
            }
        }
    )

    with patch(
        "src.output.signal_dispatcher.TelegramNotifier.send_signals",
        new_callable=AsyncMock,
    ) as mock_send:
        result = await dispatch_signal_alerts(
            signals, cfg, AlertsConfig(telegram_enabled=True)
        )

    assert result["telegram_sent"] == 1
    mock_send.assert_awaited_once_with(signals)
