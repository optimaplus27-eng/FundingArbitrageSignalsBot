"""Tests for fallback adapter chain."""

from __future__ import annotations

import pytest

from src.data.exceptions import DataSourceError
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import DataSourceKind, ExchangeConfig, NormalizedFundingData


def _sample(ex_id: str, source: DataSourceKind) -> list[NormalizedFundingData]:
    return [
        NormalizedFundingData(
            exchange_id=ex_id,
            symbol="BTC/USDT",
            funding_rate=0.0002,
            mark_price=65000.0,
            source=source,
        )
    ]


@pytest.mark.asyncio
async def test_fallback_uses_second_source() -> None:
    configs = [
        ExchangeConfig(
            id="binance",
            name="Binance",
            priority=["rest", "websocket", "web"],
            default_commission=0.0004,
        )
    ]

    async def fail_rest(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        raise DataSourceError("rest down")

    async def ok_ws(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        return _sample(ex_id, DataSourceKind.WEBSOCKET)

    adapter = FallbackAdapter(configs, rest_fetcher=fail_rest, websocket_fetcher=ok_ws)
    row = await adapter.fetch("binance", "BTC/USDT")
    assert row.source == DataSourceKind.WEBSOCKET
    assert adapter.get_status("binance").indicator == "YELLOW"


@pytest.mark.asyncio
async def test_fallback_adapter_applies_ws_dynamic_config(monkeypatch) -> None:
    configs = [
        ExchangeConfig(
            id="binance",
            name="Binance",
            priority=["websocket"],
            default_commission=0.0004,
            ws_dynamic=True,
            ws_concurrency=4,
            ws_max_concurrency=8,
            ws_timeout=3.0,
            ws_retries=1,
            ws_backoff_base=0.1,
            ws_scale_up_threshold=0.02,
            ws_scale_down_idle=2.0,
        )
    ]
    captured: dict[str, object] = {}

    async def fake_fetch(self, exchange_id: str, symbols: list[str]):
        captured["dynamic"] = self._dynamic
        captured["max_concurrency"] = self._max_concurrency
        captured["concurrency"] = self._concurrency
        captured["scale_up_threshold"] = self._scale_up_threshold
        captured["scale_down_idle"] = self._scale_down_idle
        return _sample(exchange_id, DataSourceKind.WEBSOCKET)

    monkeypatch.setattr("src.data.fetchers.DefaultWSFetcher.fetch", fake_fetch)

    adapter = FallbackAdapter(configs)
    row = await adapter.fetch("binance", "BTC/USDT")

    assert row.source == DataSourceKind.WEBSOCKET
    assert captured["dynamic"] is True
    assert captured["max_concurrency"] == 8
    assert captured["concurrency"] == 4
    assert captured["scale_up_threshold"] == 0.02
    assert captured["scale_down_idle"] == 2.0


@pytest.mark.asyncio
async def test_fallback_all_fail() -> None:
    configs = [
        ExchangeConfig(
            id="bybit",
            name="Bybit",
            priority=["rest"],
            default_commission=0.0006,
        )
    ]

    async def fail(_ex: str, _sym: str) -> list[NormalizedFundingData]:
        raise DataSourceError("down")

    adapter = FallbackAdapter(configs, rest_fetcher=fail)
    with pytest.raises(DataSourceError):
        await adapter.fetch("bybit")
    assert adapter.get_status("bybit").indicator == "RED"