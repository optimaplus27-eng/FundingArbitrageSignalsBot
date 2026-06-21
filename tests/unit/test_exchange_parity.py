"""Ensure all registered exchanges have matching REST/WS/UI coverage."""

from __future__ import annotations

import pytest

from src.data.connection_utils import fetch_timeout_seconds
from src.data.exchange_registry import (
    PASSPHRASE_EXCHANGES,
    SUPPORTED_EXCHANGES,
    SUPPORTED_REST_EXCHANGES,
    SUPPORTED_WS_EXCHANGES,
)
from src.data.exceptions import DataSourceError
from src.data.models import ExchangeConfig
from src.data.requests_fetcher import RequestsFetcher
from src.data.ws_fetcher import SUPPORTED_WS_EXCHANGES, WebSocketFetcher


def _minimal_exchange_config(exchange_id: str) -> ExchangeConfig:
    return ExchangeConfig(
        id=exchange_id,
        name=exchange_id.title(),
        enabled=True,
        priority=["rest", "websocket"],
        default_commission=0.0004,
        ws_concurrency=10,
        ws_timeout=10.0,
        ws_retries=3,
        market_type="futures",
        symbol_format="USDT",
        api_passphrase="pass" if exchange_id in PASSPHRASE_EXCHANGES else None,
    )


def test_registry_sets_are_identical() -> None:
    assert SUPPORTED_REST_EXCHANGES == SUPPORTED_WS_EXCHANGES == SUPPORTED_EXCHANGES
    assert SUPPORTED_WS_EXCHANGES == SUPPORTED_EXCHANGES


@pytest.mark.parametrize("exchange_id", sorted(SUPPORTED_EXCHANGES))
def test_rest_fetcher_has_handler(exchange_id: str) -> None:
    fetcher = RequestsFetcher(_minimal_exchange_config(exchange_id))
    assert hasattr(fetcher, f"_fetch_{exchange_id}")


@pytest.mark.parametrize("exchange_id", sorted(SUPPORTED_WS_EXCHANGES))
def test_ws_fetcher_has_handler(exchange_id: str) -> None:
    fetcher = WebSocketFetcher()
    assert hasattr(fetcher, f"_fetch_{exchange_id}")


def test_requests_fetcher_dispatch_covers_registry() -> None:
    fetcher = RequestsFetcher(_minimal_exchange_config("binance"))
    for exchange_id in SUPPORTED_EXCHANGES:
        try:
            fetcher.fetch(exchange_id, [])
        except DataSourceError as exc:
            pytest.fail(f"{exchange_id} missing from RequestsFetcher.fetch(): {exc}")


@pytest.mark.asyncio
async def test_ws_fetcher_rejects_unknown_exchange() -> None:
    with pytest.raises(DataSourceError, match="not supported"):
        await WebSocketFetcher().fetch("unknown", "BTC/USDT")


@pytest.mark.parametrize("exchange_id", sorted(SUPPORTED_EXCHANGES))
def test_fetch_timeout_from_config(exchange_id: str) -> None:
    cfg = _minimal_exchange_config(exchange_id)
    cfg.ws_timeout = 7.5
    assert fetch_timeout_seconds(cfg) == 7.5
