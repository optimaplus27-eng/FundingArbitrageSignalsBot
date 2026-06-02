"""Tests for multi-symbol fetch."""

from __future__ import annotations

import pytest

from src.data.exceptions import DataSourceError
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import DataSourceKind, ExchangeConfig, NormalizedFundingData


def _cfg(ex_id: str) -> ExchangeConfig:
    return ExchangeConfig(
        id=ex_id,
        name=ex_id,
        enabled=True,
        priority=["rest", "websocket"],
        default_commission=0.0004,
    )


@pytest.mark.asyncio
async def test_fetch_many_all_symbols() -> None:
    symbols = ["BTC/USDT", "ETH/USDT"]

    async def rest(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        return [
            NormalizedFundingData(
                exchange_id=ex_id,
                symbol=symbol,
                funding_rate=0.0001,
                mark_price=1000.0 if "ETH" in symbol else 65000.0,
                source=DataSourceKind.REST,
            )
        ]

    adapter = FallbackAdapter([_cfg("binance")], symbols=symbols, rest_fetcher=rest)
    rows = await adapter.fetch_many("binance", symbols)
    assert len(rows) == 2
    assert {r.symbol for r in rows} == set(symbols)


@pytest.mark.asyncio
async def test_fetch_all_enabled_multiple_exchanges() -> None:
    symbols = ["BTC/USDT", "ETH/USDT"]

    async def rest(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        return [
            NormalizedFundingData(
                exchange_id=ex_id,
                symbol=symbol,
                funding_rate=0.0002,
                mark_price=65000.0,
                source=DataSourceKind.REST,
            )
        ]

    adapter = FallbackAdapter(
        [_cfg("binance"), _cfg("bybit")],
        symbols=symbols,
        rest_fetcher=rest,
    )
    rows = await adapter.fetch_all_enabled()
    assert len(rows) == 4
    assert len({(r.exchange_id, r.symbol) for r in rows}) == 4


@pytest.mark.asyncio
async def test_fetch_many_rest_batch_then_fallback() -> None:
    symbols = ["BTC/USDT", "ETH/USDT"]

    async def rest_per_symbol(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        if symbol == "BTC/USDT":
            return [
                NormalizedFundingData(
                    exchange_id=ex_id,
                    symbol=symbol,
                    funding_rate=0.0001,
                    mark_price=65000.0,
                    source=DataSourceKind.REST,
                )
            ]
        raise DataSourceError("rest not available for symbol")

    async def ws_fallback(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        return [
            NormalizedFundingData(
                exchange_id=ex_id,
                symbol=symbol,
                funding_rate=0.0002,
                mark_price=2000.0,
                source=DataSourceKind.WEBSOCKET,
            )
        ]

    adapter = FallbackAdapter(
        [_cfg("binance")],
        symbols=symbols,
        rest_fetcher=rest_per_symbol,
        websocket_fetcher=ws_fallback,
    )
    rows = await adapter.fetch_many("binance", symbols)
    assert len(rows) == 2
    assert {r.source for r in rows} == {DataSourceKind.REST, DataSourceKind.WEBSOCKET}


@pytest.mark.asyncio
async def test_set_symbols_rejects_empty() -> None:
    adapter = FallbackAdapter([_cfg("binance")])
    with pytest.raises(ValueError):
        adapter.set_symbols([])