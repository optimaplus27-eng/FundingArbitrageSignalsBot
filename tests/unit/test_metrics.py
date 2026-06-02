"""Tests for metrics collection."""

from __future__ import annotations

import asyncio
import pytest

# Import directly to avoid circular imports through src.utils.__init__
from src.utils.metrics import MetricsCollector, get_metrics, reset_metrics, get_metrics_text_summary


@pytest.fixture
def metrics():
    """Create a fresh MetricsCollector for each test."""
    m = MetricsCollector(max_events=100, max_snapshots=100)
    return m


@pytest.mark.asyncio
async def test_record_scale_event(metrics):
    """Test recording scale-up and scale-down events."""
    await metrics.record_scale_event("binance", "up", 10, 20)
    await asyncio.sleep(0.01)  # Ensure different timestamps
    await metrics.record_scale_event("binance", "down", 20, 10)
    
    events = await metrics.get_scale_events("binance")
    assert len(events) == 2
    # Events are sorted by timestamp descending (most recent first)
    assert events[0].direction == "down"
    assert events[1].direction == "up"
    assert events[0].from_value == 20
    assert events[0].to_value == 10


@pytest.mark.asyncio
async def test_record_concurrency_snapshot(metrics):
    """Test recording concurrency snapshots and peak tracking."""
    await metrics.record_concurrency_snapshot("binance", current=5, limit=10)
    await asyncio.sleep(0.01)
    await metrics.record_concurrency_snapshot("binance", current=15, limit=20)
    await asyncio.sleep(0.01)
    await metrics.record_concurrency_snapshot("binance", current=10, limit=20)
    
    peak = await metrics.get_peak_concurrency("binance")
    assert peak == 15
    
    snapshots = await metrics.get_concurrency_snapshots("binance")
    assert len(snapshots) == 3
    assert snapshots[0].current == 10  # most recent


@pytest.mark.asyncio
async def test_peak_concurrency_not_decreases(metrics):
    """Test that peak concurrency only increases."""
    await metrics.record_concurrency_snapshot("binance", current=20, limit=20)
    await metrics.record_concurrency_snapshot("binance", current=10, limit=20)
    await metrics.record_concurrency_snapshot("binance", current=15, limit=20)
    
    peak = await metrics.get_peak_concurrency("binance")
    assert peak == 20


@pytest.mark.asyncio
async def test_multiple_exchanges(metrics):
    """Test tracking metrics for multiple exchanges."""
    await metrics.record_scale_event("binance", "up", 10, 20)
    await metrics.record_scale_event("bybit", "up", 5, 10)
    
    all_events = await metrics.get_scale_events()
    assert len(all_events) == 2
    
    binance_events = await metrics.get_scale_events("binance")
    assert len(binance_events) == 1
    
    summary = await metrics.get_metrics_summary()
    assert summary["peak_concurrency"] == {}  # no snapshots yet
    assert summary["scale_events_count"]["binance"] == 1
    assert summary["scale_events_count"]["bybit"] == 1


@pytest.mark.asyncio
async def test_reset_metrics(metrics):
    """Test resetting metrics."""
    await metrics.record_scale_event("binance", "up", 10, 20)
    await metrics.record_concurrency_snapshot("binance", current=15, limit=20)
    
    await metrics.reset("binance")
    
    events = await metrics.get_scale_events("binance")
    assert len(events) == 0
    
    peak = await metrics.get_peak_concurrency("binance")
    assert peak == 0


@pytest.mark.asyncio
async def test_scale_event_limits(metrics):
    """Test that event history is limited."""
    for i in range(150):
        await metrics.record_scale_event("binance", "up", 10, 20)
    
    events = await metrics.get_scale_events("binance")
    assert len(events) <= 100  # max_events limit


@pytest.mark.asyncio
async def test_get_metrics_last_n(metrics):
    """Test getting last N events."""
    for i in range(10):
        await metrics.record_scale_event("binance", "up", 10, 20)
    
    events = await metrics.get_scale_events("binance", last_n=3)
    assert len(events) == 3


def test_get_metrics_text_summary_sync():
    """Test synchronous text summary function."""
    reset_metrics()
    metrics = get_metrics()
    
    # Run some async operations
    asyncio.run(metrics.record_scale_event("binance", "up", 10, 20))
    asyncio.run(metrics.record_concurrency_snapshot("binance", current=15, limit=20))
    
    from src.utils.metrics import get_metrics_text_summary
    summary = get_metrics_text_summary()
    
    assert "=== WebSocket Fetcher Metrics ===" in summary
    assert "binance" in summary
    assert "15" in summary  # peak concurrency
    
    reset_metrics()


@pytest.mark.asyncio
async def test_metrics_with_multi_symbol_fetch():
    """Test that metrics correctly track concurrent operations for multiple symbols."""
    metrics = MetricsCollector()
    
    # Simulate concurrent fetches for 5 symbols
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "ADA/USDT", "DOT/USDT"]
    
    # All symbols start fetching concurrently (5 concurrent operations)
    for sym in symbols:
        await metrics.record_concurrency_snapshot("binance", current=1, limit=10)
        await asyncio.sleep(0.001)  # Small delay to create different timestamps
    
    # Peak should be 1 (we're recording per-symbol, not cumulative in this test)
    peak = await metrics.get_peak_concurrency("binance")
    assert peak == 1
    
    # Get all snapshots
    snapshots = await metrics.get_concurrency_snapshots("binance")
    assert len(snapshots) == 5


@pytest.mark.asyncio
async def test_metrics_scale_events_multi_exchange():
    """Test scale events are tracked separately per exchange."""
    metrics = MetricsCollector()
    
    # Scale events on different exchanges
    await metrics.record_scale_event("binance", "up", 10, 20)
    await metrics.record_scale_event("bybit", "up", 5, 10)
    await metrics.record_scale_event("okx", "down", 20, 10)
    
    # Check per-exchange events
    assert len(await metrics.get_scale_events("binance")) == 1
    assert len(await metrics.get_scale_events("bybit")) == 1
    assert len(await metrics.get_scale_events("okx")) == 1
    
    # Check total
    all_events = await metrics.get_scale_events()
    assert len(all_events) == 3
    
    # Check summary
    summary = await metrics.get_metrics_summary()
    assert summary["scale_events_count"]["binance"] == 1
    assert summary["scale_events_count"]["bybit"] == 1
    assert summary["scale_events_count"]["okx"] == 1
