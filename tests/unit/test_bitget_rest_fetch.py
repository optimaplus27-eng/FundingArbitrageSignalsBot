"""Unit tests for Bitget REST fetcher (mocked HTTP)."""

from __future__ import annotations

from unittest.mock import Mock, patch

import pytest

from src.data.models import DataSourceKind, ExchangeConfig
from src.data.requests_fetcher import RequestsFetcher


@pytest.fixture
def bitget_config() -> ExchangeConfig:
    return ExchangeConfig(
        id="bitget",
        name="BitGet",
        enabled=True,
        priority=["rest"],
        default_commission=0.0006,
        ws_concurrency=10,
        ws_timeout=10.0,
        ws_retries=3,
        market_type="futures",
        symbol_format="USDT",
        api_passphrase="test",
    )


def _mock_response(status_code: int, payload: dict) -> Mock:
    response = Mock()
    response.status_code = status_code
    response.json.return_value = payload
    return response


def test_bitget_rest_fetch_success(bitget_config: ExchangeConfig) -> None:
    fetcher = RequestsFetcher(bitget_config)
    payload = {
        "code": "00000",
        "msg": "success",
        "data": [
            {
                "symbol": "BTCUSDT",
                "fundingRate": "0.00012000",
                "markPrice": "65200.5",
                "nextFundingTime": "1700000000000",
            }
        ],
    }

    with patch.object(
        fetcher._session,
        "get",
        return_value=_mock_response(200, payload),
    ) as mock_get:
        rows = fetcher.fetch("bitget", ["BTC/USDT"])

    mock_get.assert_called_once()
    assert len(rows) == 1
    row = rows[0]
    assert row.exchange_id == "bitget"
    assert row.symbol == "BTC/USDT"
    assert row.funding_rate == pytest.approx(0.00012)
    assert row.mark_price == pytest.approx(65200.5)
    assert row.source == DataSourceKind.REST
    assert row.next_funding_time is not None


def test_bitget_rest_fetch_uses_mark_px_fallback(bitget_config: ExchangeConfig) -> None:
    fetcher = RequestsFetcher(bitget_config)
    payload = {
        "code": "0",
        "data": {
            "symbol": "ETHUSDT",
            "fundingRate": "0.00005000",
            "markPx": "3500.25",
        },
    }

    with patch.object(
        fetcher._session,
        "get",
        return_value=_mock_response(200, payload),
    ):
        rows = fetcher.fetch("bitget", ["ETH/USDT"])

    assert len(rows) == 1
    assert rows[0].mark_price == pytest.approx(3500.25)


def test_bitget_rest_fetch_skips_api_error(bitget_config: ExchangeConfig) -> None:
    fetcher = RequestsFetcher(bitget_config)

    with patch.object(
        fetcher._session,
        "get",
        return_value=_mock_response(404, {}),
    ):
        rows = fetcher.fetch("bitget", ["BTC/USDT"])

    assert rows == []
