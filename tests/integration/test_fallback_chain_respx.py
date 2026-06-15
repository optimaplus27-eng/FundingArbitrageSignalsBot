"""Integration tests: mocked exchange HTTP (respx) + fallback chain."""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest
import respx

from src.core.signal_engine import SignalEngine, SignalEngineConfig
from src.data.exceptions import DataSourceError
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import DataSourceKind, ExchangeConfig, NormalizedFundingData
from src.data.pipeline import calculate_metrics, normalize_and_group, validate_raw_data


BINANCE_URL = "https://fapi.binance.com/fapi/v1/premiumIndex"
BYBIT_URL = "https://api.bybit.com/v5/market/tickers"


@respx.mock
@pytest.mark.asyncio
async def test_respx_mock_binance_response() -> None:
    respx.get(BINANCE_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "symbol": "BTCUSDT",
                "lastFundingRate": "0.00010000",
                "markPrice": "65000.50",
            },
        )
    )
    async with httpx.AsyncClient() as client:
        response = await client.get(BINANCE_URL, params={"symbol": "BTCUSDT"})
    assert response.status_code == 200
    payload = response.json()
    assert float(payload["lastFundingRate"]) == pytest.approx(0.0001)


@pytest.mark.asyncio
async def test_fallback_chain_rest_then_websocket() -> None:
    configs = [
        ExchangeConfig(
            id="binance",
            name="Binance",
            enabled=True,
            priority=["rest", "websocket", "web"],
            default_commission=0.0004,
        )
    ]

    async def fail_rest(_ex: str, _sym: str) -> list[NormalizedFundingData]:
        raise DataSourceError("REST unavailable")

    async def ok_ws(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        return [
            NormalizedFundingData(
                exchange_id=ex_id,
                symbol=symbol,
                funding_rate=0.0002,
                mark_price=65000.0,
                source=DataSourceKind.WEBSOCKET,
                fetched_at=datetime(2026, 5, 31, tzinfo=timezone.utc),
            )
        ]

    adapter = FallbackAdapter(configs, rest_fetcher=fail_rest, websocket_fetcher=ok_ws)
    row = await adapter.fetch("binance", "BTC/USDT")
    assert row.source == DataSourceKind.WEBSOCKET
    assert adapter.get_status("binance").indicator == "YELLOW"


@respx.mock
@pytest.mark.asyncio
async def test_respx_to_pipeline_to_signals() -> None:
    """Mock exchange API -> DataFrame -> pipeline -> signal engine."""
    respx.get(BINANCE_URL).mock(
        return_value=httpx.Response(
            200,
            json={"symbol": "BTCUSDT", "lastFundingRate": "0.00005000", "markPrice": "65000"},
        )
    )
    respx.get(BYBIT_URL).mock(
        return_value=httpx.Response(
            200,
            json={"result": {"list": [{"symbol": "BTCUSDT", "fundingRate": "0.00090000", "markPrice": "65100"}]}},
        )
    )

    async with httpx.AsyncClient() as client:
        binance = (await client.get(BINANCE_URL, params={"symbol": "BTCUSDT"})).json()
        bybit = (await client.get(BYBIT_URL)).json()["result"]["list"][0]

    import pandas as pd

    df = pd.DataFrame(
        [
            {
                "exchange_id": "binance",
                "symbol": "BTCUSDT",
                "funding_rate": float(binance["lastFundingRate"]),
                "mark_price": float(binance["markPrice"]),
                "commission": 0.0,
                "open_interest": 1000.0,
                "volume_24h": 500.0,
            },
            {
                "exchange_id": "bybit",
                "symbol": "BTCUSDT",
                "funding_rate": float(bybit["fundingRate"]),
                "mark_price": float(bybit["markPrice"]),
                "commission": 0.0,
                "open_interest": 2000.0,
                "volume_24h": 1000.0,
            },
        ]
    )
    df = validate_raw_data(df)
    df = normalize_and_group(df)
    metrics = calculate_metrics(df)

    engine = SignalEngine(SignalEngineConfig(trade_amount_per_leg=10000.0, liquidity_threshold=0.0))
    signals = engine.generate_signals(metrics, active_exchange_ids=["binance", "bybit"])
    assert len(signals) == 1
    assert signals[0].net_profit > 0
    assert signals[0].spread_fund != 0.0