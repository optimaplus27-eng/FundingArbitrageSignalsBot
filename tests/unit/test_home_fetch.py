"""Tests for Home tab data fetch (parallel fetch_all_enabled)."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

import pytest

from src.data.models import DataSourceKind, NormalizedFundingData
from src.ui.app import AppState, SettingsUI
from src.utils.config_manager import AppConfig, ConfigManager


@pytest.mark.asyncio
async def test_home_fetch_uses_fetch_all_enabled() -> None:
    """Home must fetch all exchanges in parallel like the orchestrator."""
    manager = Mock(spec=ConfigManager)
    manager.load.return_value = AppConfig(symbols=["BTC/USDT", "ETH/USDT"])

    adapter = Mock()
    adapter.fetch_all_enabled = AsyncMock(
        return_value=[
            NormalizedFundingData(
                exchange_id="binance",
                symbol="BTC/USDT",
                funding_rate=0.0001,
                mark_price=65000.0,
                source=DataSourceKind.REST,
            ),
            NormalizedFundingData(
                exchange_id="bybit",
                symbol="BTC/USDT",
                funding_rate=0.00005,
                mark_price=64980.0,
                source=DataSourceKind.REST,
            ),
        ]
    )

    state = AppState(config=manager.load())
    ui = SettingsUI(state, manager, adapter=adapter)

    rows = await ui._do_fetch(["BTC/USDT", "ETH/USDT"])

    adapter.fetch_all_enabled.assert_awaited_once_with(["BTC/USDT", "ETH/USDT"])
    assert len(rows) == 2
