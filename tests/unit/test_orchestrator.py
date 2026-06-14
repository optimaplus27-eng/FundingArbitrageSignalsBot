"""Tests for orchestrator cycle with mocked fetcher."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.core.orchestrator import Orchestrator
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import DataSourceKind, ExchangeConfig, NormalizedFundingData
from src.ui.app import AppState
from src.utils.config_manager import AppConfig, ConfigManager


def _sample(ex_id: str, rate: float) -> list[NormalizedFundingData]:
    return [
        NormalizedFundingData(
            exchange_id=ex_id,
            symbol="BTC/USDT",
            funding_rate=rate,
            mark_price=65000.0,
            open_interest=1000.0,
            volume_24h=500.0,
            source=DataSourceKind.REST,
            fetched_at=datetime(2026, 5, 31, tzinfo=timezone.utc),
        )
    ]


@pytest.mark.asyncio
async def test_orchestrator_run_cycle_with_mock_fetcher(tmp_path) -> None:
    from src.utils.config_manager import SymbolConfig
    
    cfg_path = tmp_path / "exchanges.yaml"
    manager = ConfigManager(cfg_path)
    manager.save(
        AppConfig(
            trade_amount_per_leg=10000.0,
            liquidity_threshold=0.0,
            symbols=SymbolConfig(manual=["BTC/USDT"], auto=[]),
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

    async def fetch_binance(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        return _sample(ex_id, 0.0)

    async def fetch_bybit(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        return _sample(ex_id, 0.001)

    configs = manager.load().exchanges
    adapter = FallbackAdapter(configs, rest_fetcher=fetch_binance)

    state = AppState(config=manager.load())
    orch = Orchestrator(
        adapter=adapter,
        config_manager=manager,
        app_state=state,
    )

    async def fetch_all_enabled() -> list[NormalizedFundingData]:
        return [
            (await fetch_binance("binance", "BTC/USDT"))[0],
            (await fetch_bybit("bybit", "BTC/USDT"))[0],
        ]

    adapter.fetch_all_enabled = fetch_all_enabled  # type: ignore[method-assign]

    signals = await orch.run_cycle()
    assert len(signals) >= 1
    assert signals[0].net_profit > 0