"""WebSocket funding-rate fetchers for supported exchanges."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from src.data.exceptions import DataSourceError
from src.data.models import DataSourceKind, NormalizedFundingData

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 15.0

try:
    from websockets.asyncio.client import connect as ws_connect
except ImportError:  # pragma: no cover
    from websockets import connect as ws_connect  # type: ignore[no-redef]


def _symbol_base(symbol: str) -> str:
    return symbol.split("/")[0].upper()


def _symbol_quote(symbol: str) -> str:
    parts = symbol.split("/")
    return parts[1].upper() if len(parts) > 1 else "USDT"


def _to_binance_stream(symbol: str) -> str:
    return f"{_symbol_base(symbol)}{_symbol_quote(symbol)}".lower()


def _to_bybit_topic(symbol: str) -> str:
    return f"tickers.{_symbol_base(symbol)}{_symbol_quote(symbol)}"


def _to_okx_inst_id(symbol: str) -> str:
    return f"{_symbol_base(symbol)}-{_symbol_quote(symbol)}-SWAP"


async def _recv_payload(ws: Any, timeout: float) -> dict[str, Any]:
    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        msg = "WebSocket payload is not a JSON object"
        raise DataSourceError(msg)
    return payload


def _parse_float(value: Any, field: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        msg = f"Invalid {field}: {value!r}"
        raise DataSourceError(msg) from exc
    return result


class WebSocketFetcher:
    """Fetch funding rate + mark price via exchange public WebSocket APIs."""

    def __init__(self, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.timeout = timeout

    async def fetch(self, exchange_id: str, symbol: str) -> list[NormalizedFundingData]:
        """Return normalized funding data for one symbol."""
        handlers = {
            "binance": self._fetch_binance,
            "bybit": self._fetch_bybit,
            "okx": self._fetch_okx,
        }
        handler = handlers.get(exchange_id)
        if handler is None:
            msg = f"WebSocket not supported for exchange: {exchange_id}"
            raise DataSourceError(msg)
        row = await handler(exchange_id, symbol)
        return [row]

    async def _fetch_binance(self, exchange_id: str, symbol: str) -> NormalizedFundingData:
        stream = _to_binance_stream(symbol)
        url = f"wss://fstream.binance.com/ws/{stream}@markPrice"
        async with ws_connect(url, open_timeout=self.timeout) as ws:
            payload = await _recv_payload(ws, self.timeout)
            if payload.get("e") != "markPriceUpdate":
                msg = f"Unexpected Binance WS event: {payload.get('e')}"
                raise DataSourceError(msg)
            rate = _parse_float(payload.get("r"), "funding_rate")
            mark = _parse_float(payload.get("p"), "mark_price")
            return NormalizedFundingData(
                exchange_id=exchange_id,
                symbol=symbol,
                funding_rate=rate,
                mark_price=mark,
                source=DataSourceKind.WEBSOCKET,
            )

    async def _fetch_bybit(self, exchange_id: str, symbol: str) -> NormalizedFundingData:
        url = "wss://stream.bybit.com/v5/public/linear"
        topic = _to_bybit_topic(symbol)
        subscribe = {"op": "subscribe", "args": [topic]}
        async with ws_connect(url, open_timeout=self.timeout) as ws:
            await ws.send(json.dumps(subscribe))
            deadline = asyncio.get_running_loop().time() + self.timeout
            while asyncio.get_running_loop().time() < deadline:
                remaining = deadline - asyncio.get_running_loop().time()
                payload = await _recv_payload(ws, max(remaining, 0.1))
                if payload.get("topic") != topic:
                    continue
                data = payload.get("data")
                if isinstance(data, list):
                    data = data[0] if data else {}
                if not isinstance(data, dict):
                    continue
                rate_raw = data.get("fundingRate")
                mark_raw = data.get("markPrice") or data.get("lastPrice")
                if rate_raw is None or mark_raw is None:
                    continue
                rate = _parse_float(rate_raw, "funding_rate")
                mark = _parse_float(mark_raw, "mark_price")
                return NormalizedFundingData(
                    exchange_id=exchange_id,
                    symbol=symbol,
                    funding_rate=rate,
                    mark_price=mark,
                    source=DataSourceKind.WEBSOCKET,
                )
        msg = "Bybit WebSocket: funding data not received in time"
        raise DataSourceError(msg)

    async def _fetch_okx(self, exchange_id: str, symbol: str) -> NormalizedFundingData:
        inst_id = _to_okx_inst_id(symbol)
        url = "wss://ws.okx.com:8443/ws/v5/public"
        subscribe = {
            "op": "subscribe",
            "args": [
                {"channel": "funding-rate", "instId": inst_id},
                {"channel": "mark-price", "instId": inst_id},
            ],
        }
        funding_rate: float | None = None
        mark_price: float | None = None
        async with ws_connect(url, open_timeout=self.timeout) as ws:
            await ws.send(json.dumps(subscribe))
            deadline = asyncio.get_running_loop().time() + self.timeout
            while asyncio.get_running_loop().time() < deadline:
                remaining = deadline - asyncio.get_running_loop().time()
                payload = await _recv_payload(ws, max(remaining, 0.1))
                arg = payload.get("arg") or {}
                channel = arg.get("channel")
                data = payload.get("data")
                if not isinstance(data, list) or not data:
                    continue
                row = data[0]
                if not isinstance(row, dict):
                    continue
                if channel == "funding-rate" and row.get("instId") == inst_id:
                    funding_rate = _parse_float(row.get("fundingRate"), "funding_rate")
                elif channel == "mark-price" and row.get("instId") == inst_id:
                    mark_price = _parse_float(row.get("markPx"), "mark_price")
                if funding_rate is not None and mark_price is not None:
                    return NormalizedFundingData(
                        exchange_id=exchange_id,
                        symbol=symbol,
                        funding_rate=funding_rate,
                        mark_price=mark_price,
                        source=DataSourceKind.WEBSOCKET,
                    )
        msg = "OKX WebSocket: funding data not received in time"
        raise DataSourceError(msg)


async def fetch_via_websocket(
    exchange_id: str,
    symbol: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[NormalizedFundingData]:
    """Module-level helper used by FallbackAdapter."""
    fetcher = WebSocketFetcher(timeout=timeout)
    return await fetcher.fetch(exchange_id, symbol)