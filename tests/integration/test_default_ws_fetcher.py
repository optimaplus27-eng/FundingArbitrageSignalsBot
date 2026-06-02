"""Integration/load tests for DefaultWSFetcher using a mocked websocket helper."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict

import pytest

from src.data.exceptions import DataSourceError
from src.data.fetchers import DefaultWSFetcher
from src.data.models import NormalizedFundingData


@pytest.mark.asyncio
async def test_concurrency_limit(monkeypatch) -> None:
    concurrency = 3
    symbols = [f"SYM{i}" for i in range(12)]

    current = 0
    max_seen = 0

    async def fake_fetch(exchange_id: str, symbol: str):
        nonlocal current, max_seen
        current += 1
        max_seen = max(max_seen, current)
        # simulate I/O
        await asyncio.sleep(0.05)
        current -= 1
        return [
            NormalizedFundingData(
                exchange_id=exchange_id,
                symbol=symbol,
                funding_rate=0.001,
                mark_price=100.0,
                source="websocket",
            )
        ]

    monkeypatch.setattr("src.data.ws_fetcher.fetch_via_websocket", fake_fetch)

    fetcher = DefaultWSFetcher(concurrency=concurrency, timeout=1.0, retries=0, dynamic=False)
    rows = await fetcher.fetch("ex", symbols)

    assert len(rows) == len(symbols)
    assert max_seen <= concurrency


@pytest.mark.asyncio
async def test_dynamic_scaling_increases_limit(monkeypatch) -> None:
    concurrency = 2
    symbols = [f"SYM{i}" for i in range(8)]
    seen_limits: list[int] = []

    async def fake_fetch(exchange_id: str, symbol: str):
        await asyncio.sleep(0.1)
        return [
            NormalizedFundingData(
                exchange_id=exchange_id,
                symbol=symbol,
                funding_rate=0.001,
                mark_price=100.0,
                source="websocket",
            )
        ]

    async def capture_set_limit(self, new_limit: int) -> None:
        seen_limits.append(new_limit)
        await original_set_limit(self, new_limit)

    monkeypatch.setattr("src.data.ws_fetcher.fetch_via_websocket", fake_fetch)
    original_set_limit = getattr(__import__("src.data.fetchers", fromlist=["DynamicSemaphore"]).DynamicSemaphore, "set_limit")
    monkeypatch.setattr("src.data.fetchers.DynamicSemaphore.set_limit", capture_set_limit)

    fetcher = DefaultWSFetcher(
        concurrency=concurrency,
        timeout=1.0,
        retries=0,
        dynamic=True,
        max_concurrency=8,
        scale_up_threshold=0.001,
        scale_down_idle=2.0,
    )
    rows = await fetcher.fetch("ex", symbols)

    assert len(rows) == len(symbols)
    assert any(limit > concurrency for limit in seen_limits)


@pytest.mark.asyncio
async def test_retries_and_backoff(monkeypatch) -> None:
    symbols = ["A", "B"]
    attempts: dict[str, int] = defaultdict(int)

    async def flaky(exchange_id: str, symbol: str):
        attempts[symbol] += 1
        # fail first two attempts for symbol 'A', then succeed
        if symbol == "A" and attempts[symbol] <= 2:
            raise DataSourceError("transient")
        # succeed for B immediately
        await asyncio.sleep(0.01)
        return [
            NormalizedFundingData(
                exchange_id=exchange_id,
                symbol=symbol,
                funding_rate=0.002,
                mark_price=200.0,
                source="websocket",
            )
        ]

    monkeypatch.setattr("src.data.ws_fetcher.fetch_via_websocket", flaky)

    # allow 3 retries so A can succeed after 2 failures
    fetcher = DefaultWSFetcher(concurrency=2, timeout=1.0, retries=3, backoff_base=0.01)
    rows = await fetcher.fetch("ex", symbols)
    found = {r.symbol for r in rows}
    assert found == set(symbols)
    assert attempts["A"] >= 3


@pytest.mark.asyncio
async def test_timeout_leads_to_datasource_error(monkeypatch) -> None:
    symbols = ["X"]

    async def slow(exchange_id: str, symbol: str):
        # sleep longer than timeout to trigger asyncio.TimeoutError
        await asyncio.sleep(0.5)
        return [
            NormalizedFundingData(
                exchange_id=exchange_id,
                symbol=symbol,
                funding_rate=0.003,
                mark_price=300.0,
                source="websocket",
            )
        ]

    monkeypatch.setattr("src.data.ws_fetcher.fetch_via_websocket", slow)

    fetcher = DefaultWSFetcher(concurrency=1, timeout=0.05, retries=1, backoff_base=0.01)

    with pytest.raises(DataSourceError):
        await fetcher.fetch("ex", symbols)
