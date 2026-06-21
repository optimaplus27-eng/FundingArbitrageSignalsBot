"""Unit tests for WebSocket fetcher (mocked connections)."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from src.data.exceptions import DataSourceError
from src.data.models import DataSourceKind
from src.data.ws_fetcher import WebSocketFetcher, SUPPORTED_WS_EXCHANGES, _to_binance_stream, _to_okx_inst_id


def test_symbol_helpers() -> None:
    assert _to_binance_stream("BTC/USDT") == "btcusdt"
    assert _to_okx_inst_id("ETH/USDT") == "ETH-USDT-SWAP"


@pytest.mark.asyncio
async def test_binance_ws_fetch() -> None:
    payload = {
        "e": "markPriceUpdate",
        "s": "BTCUSDT",
        "p": "65000.5",
        "r": "0.00010000",
        "T": 1_700_000_000_000,
    }
    mock_ws = AsyncMock()
    mock_ws.recv = AsyncMock(return_value=json.dumps(payload))
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_ws

    with patch("src.data.ws_fetcher.ws_connect", return_value=mock_cm):
        rows = await WebSocketFetcher(timeout=5.0).fetch("binance", "BTC/USDT")

    assert len(rows) == 1
    assert rows[0].funding_rate == pytest.approx(0.0001)
    assert rows[0].mark_price == pytest.approx(65000.5)
    assert rows[0].source == DataSourceKind.WEBSOCKET
    assert rows[0].next_funding_time is not None


@pytest.mark.asyncio
async def test_bybit_ws_fetch() -> None:
    subscribe_ack = {"success": True, "ret_msg": "subscribe", "conn_id": "x"}
    ticker = {
        "topic": "tickers.BTCUSDT",
        "type": "snapshot",
        "data": {
            "symbol": "BTCUSDT",
            "fundingRate": "0.00080000",
            "markPrice": "65100",
            "nextFundingTime": "1700000000000",
        },
    }
    mock_ws = AsyncMock()
    mock_ws.recv = AsyncMock(side_effect=[json.dumps(subscribe_ack), json.dumps(ticker)])
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_ws

    with patch("src.data.ws_fetcher.ws_connect", return_value=mock_cm):
        rows = await WebSocketFetcher(timeout=5.0).fetch("bybit", "BTC/USDT")

    assert rows[0].funding_rate == pytest.approx(0.0008)
    assert rows[0].mark_price == pytest.approx(65100.0)
    assert rows[0].next_funding_time is not None


@pytest.mark.asyncio
async def test_okx_ws_fetch() -> None:
    funding = {
        "arg": {"channel": "funding-rate", "instId": "BTC-USDT-SWAP"},
        "data": [
            {
                "instId": "BTC-USDT-SWAP",
                "fundingRate": "0.00005000",
                "nextFundingTime": "1700000000000",
            }
        ],
    }
    mark = {
        "arg": {"channel": "mark-price", "instId": "BTC-USDT-SWAP"},
        "data": [{"instId": "BTC-USDT-SWAP", "markPx": "65000"}],
    }
    mock_ws = AsyncMock()
    mock_ws.recv = AsyncMock(side_effect=[json.dumps(funding), json.dumps(mark)])
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_ws

    with patch("src.data.ws_fetcher.ws_connect", return_value=mock_cm):
        rows = await WebSocketFetcher(timeout=5.0).fetch("okx", "BTC/USDT")

    assert rows[0].funding_rate == pytest.approx(0.00005)
    assert rows[0].mark_price == pytest.approx(65000.0)
    assert rows[0].next_funding_time is not None


@pytest.mark.asyncio
async def test_bitget_ws_fetch() -> None:
    subscribe_ack = {"event": "subscribe", "arg": {"channel": "ticker", "instId": "BTCUSDT"}}
    ticker = {
        "arg": {
            "instType": "USDT-FUTURES",
            "channel": "ticker",
            "instId": "BTCUSDT",
        },
        "data": [
            {
                "instId": "BTCUSDT",
                "fundingRate": "0.00012000",
                "markPrice": "65200",
                "nextFundingTime": "1700000000000",
            }
        ],
    }
    mock_ws = AsyncMock()
    mock_ws.recv = AsyncMock(side_effect=[json.dumps(subscribe_ack), json.dumps(ticker)])
    mock_ws.send = AsyncMock()
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_ws

    with patch("src.data.ws_fetcher.ws_connect", return_value=mock_cm):
        rows = await WebSocketFetcher(timeout=5.0).fetch("bitget", "BTC/USDT")

    assert rows[0].funding_rate == pytest.approx(0.00012)
    assert rows[0].mark_price == pytest.approx(65200.0)
    assert rows[0].next_funding_time is not None


def test_supported_ws_exchanges_matches_registry() -> None:
    from src.data.exchange_registry import SUPPORTED_WS_EXCHANGES as REGISTRY_WS

    assert SUPPORTED_WS_EXCHANGES == REGISTRY_WS


@pytest.mark.asyncio
async def test_unsupported_exchange() -> None:
    with pytest.raises(DataSourceError, match="not supported"):
        await WebSocketFetcher().fetch("unknown", "BTC/USDT")


@pytest.mark.asyncio
async def test_fallback_adapter_uses_websocket() -> None:
    from src.data.fallback_adapter import FallbackAdapter
    from src.data.models import ExchangeConfig, NormalizedFundingData

    async def fail_rest(_ex: str, _sym: str) -> list[NormalizedFundingData]:
        raise DataSourceError("rest down")

    async def ok_ws(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
        return [
            NormalizedFundingData(
                exchange_id=ex_id,
                symbol=symbol,
                funding_rate=0.0002,
                mark_price=65000.0,
                source=DataSourceKind.WEBSOCKET,
            )
        ]

    configs = [
        ExchangeConfig(
            id="binance",
            name="Binance",
            enabled=True,
            priority=["rest", "websocket"],
            default_commission=0.0004,
        )
    ]
    adapter = FallbackAdapter(configs, rest_fetcher=fail_rest, websocket_fetcher=ok_ws)
    row = await adapter.fetch("binance", "BTC/USDT")
    assert row.source == DataSourceKind.WEBSOCKET
    assert adapter.get_status("binance").indicator == "YELLOW"