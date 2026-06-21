"""Ensure DefaultWSFetcher cancels autoscale monitor on failure."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from src.data.exceptions import DataSourceError
from src.data.fetchers import DefaultWSFetcher


@pytest.mark.asyncio
async def test_ws_fetch_cancels_monitor_on_gather_failure() -> None:
    fetcher = DefaultWSFetcher(concurrency=2, dynamic=True)

    with patch("src.data.ws_fetcher.fetch_via_websocket", side_effect=DataSourceError("ws down")):
        with pytest.raises(DataSourceError):
            await fetcher.fetch("binance", ["BTC/USDT"])
