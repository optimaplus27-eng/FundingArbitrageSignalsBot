"""Tests for orchestrator using shared signal pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest

from src.core.orchestrator import Orchestrator
from src.core.signal_pipeline import SignalFilterOptions, build_filtered_signals
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import DataSourceKind, ExchangeConfig, NormalizedFundingData
from src.output.csv_exporter import CsvExporter
from src.ui.app import AppState
from src.utils.config_manager import AppConfig, ConfigManager, SymbolConfig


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


def _metrics_df(symbols: list[str]) -> pd.DataFrame:
    rows = []
    for i, symbol in enumerate(symbols):
        spread = 0.0005 * (i + 1)
        rows.extend(
            [
                {
                    "symbol": symbol,
                    "exchange_id": "binance",
                    "funding_rate": 0.0001,
                    "mark_price": 1000.0 + i,
                    "commission": 0.0,
                    "open_interest": 1000.0,
                    "volume_24h": 500.0,
                    "liquidity_score": 2.0,
                },
                {
                    "symbol": symbol,
                    "exchange_id": "bybit",
                    "funding_rate": 0.0001 + spread,
                    "mark_price": 1001.0 + i,
                    "commission": 0.0,
                    "open_interest": 2000.0,
                    "volume_24h": 1000.0,
                    "liquidity_score": 2.0,
                },
            ]
        )
    return pd.DataFrame(rows)


def test_build_filtered_signals_returns_all_symbols() -> None:
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "DOGE/USDT"]
    filtered = build_filtered_signals(
        _metrics_df(symbols),
        trade_amount_per_leg=10000.0,
        liquidity_threshold=0.0,
        active_exchange_ids=["binance", "bybit"],
        filter_options=SignalFilterOptions(require_positive_pnl=True),
    )
    assert len(filtered) == 5


@pytest.mark.asyncio
async def test_orchestrator_exports_all_filtered_not_top_n(tmp_path) -> None:
    cfg_path = tmp_path / "exchanges.yaml"
    manager = ConfigManager(cfg_path)
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "DOGE/USDT"]
    manager.save(
        AppConfig(
            trade_amount_per_leg=10000.0,
            liquidity_threshold=0.0,
            top_n_signals=2,
            symbols=SymbolConfig(manual=symbols, auto=[]),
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

    state = AppState(config=manager.load())
    orch = Orchestrator(adapter=adapter, config_manager=manager, app_state=state)

    exported: list = []

    def capture_csv(self, signals):  # noqa: ARG001
        exported.extend(signals)
        return tmp_path / "current.csv"

    with patch.object(CsvExporter, "export", capture_csv):
        with patch(
            "src.core.orchestrator.dispatch_signal_alerts",
            new_callable=AsyncMock,
        ):
            signals = await orch.run_cycle()

    assert len(signals) == 5
    assert len(exported) == 5
