"""Metrics collection for WebSocket fetcher diagnostics."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Literal
from collections import deque

# Use str instead of ExchangeId to avoid circular imports
ExchangeId = str


@dataclass
class ScaleEvent:
    """Record of a scaling event."""

    timestamp: float
    direction: Literal["up", "down"]
    from_value: int
    to_value: int
    exchange_id: ExchangeId


@dataclass
class ConcurrencySnapshot:
    """Snapshot of concurrency at a point in time."""

    timestamp: float
    exchange_id: ExchangeId
    current: int
    limit: int


class MetricsCollector:
    """Collects and stores diagnostics metrics for WebSocket fetcher."""

    def __init__(self, max_events: int = 1000, max_snapshots: int = 1000):
        self._scale_events: dict[ExchangeId, deque[ScaleEvent]] = {}
        self._concurrency_snapshots: dict[ExchangeId, deque[ConcurrencySnapshot]] = {}
        self._peak_concurrency: dict[ExchangeId, int] = {}
        self._lock = asyncio.Lock()
        self._max_events = max_events
        self._max_snapshots = max_snapshots

    async def record_scale_event(
        self,
        exchange_id: ExchangeId,
        direction: Literal["up", "down"],
        from_value: int,
        to_value: int,
    ) -> None:
        """Record a scale-up or scale-down event."""
        async with self._lock:
            if exchange_id not in self._scale_events:
                self._scale_events[exchange_id] = deque(maxlen=self._max_events)
            event = ScaleEvent(
                timestamp=time.time(),
                direction=direction,
                from_value=from_value,
                to_value=to_value,
                exchange_id=exchange_id,
            )
            self._scale_events[exchange_id].append(event)

    async def record_concurrency_snapshot(
        self,
        exchange_id: ExchangeId,
        current: int,
        limit: int,
    ) -> None:
        """Record a concurrency snapshot."""
        async with self._lock:
            if exchange_id not in self._concurrency_snapshots:
                self._concurrency_snapshots[exchange_id] = deque(maxlen=self._max_snapshots)
            snapshot = ConcurrencySnapshot(
                timestamp=time.time(),
                exchange_id=exchange_id,
                current=current,
                limit=limit,
            )
            self._concurrency_snapshots[exchange_id].append(snapshot)

            # Update peak concurrency
            if exchange_id not in self._peak_concurrency:
                self._peak_concurrency[exchange_id] = 0
            if current > self._peak_concurrency[exchange_id]:
                self._peak_concurrency[exchange_id] = current

    async def get_peak_concurrency(self, exchange_id: ExchangeId | None = None) -> dict[ExchangeId, int]:
        """Get peak concurrency values. If exchange_id provided, return single value."""
        async with self._lock:
            if exchange_id:
                return self._peak_concurrency.get(exchange_id, 0)
            return dict(self._peak_concurrency)

    async def get_scale_events(
        self,
        exchange_id: ExchangeId | None = None,
        last_n: int | None = None,
    ) -> list[ScaleEvent]:
        """Get scale events. If exchange_id provided, filter to that exchange."""
        async with self._lock:
            if exchange_id:
                events = list(self._scale_events.get(exchange_id, []))
            else:
                events = []
                for ex_events in self._scale_events.values():
                    events.extend(ex_events)
            
            events.sort(key=lambda e: e.timestamp, reverse=True)
            if last_n:
                events = events[:last_n]
            return events

    async def get_concurrency_snapshots(
        self,
        exchange_id: ExchangeId | None = None,
        last_n: int | None = None,
    ) -> list[ConcurrencySnapshot]:
        """Get concurrency snapshots. If exchange_id provided, filter to that exchange."""
        async with self._lock:
            if exchange_id:
                snapshots = list(self._concurrency_snapshots.get(exchange_id, []))
            else:
                snapshots = []
                for ex_snapshots in self._concurrency_snapshots.values():
                    snapshots.extend(ex_snapshots)
            
            snapshots.sort(key=lambda s: s.timestamp, reverse=True)
            if last_n:
                snapshots = snapshots[:last_n]
            return snapshots

    async def get_metrics_summary(self) -> dict:
        """Get a summary of all metrics."""
        async with self._lock:
            summary = {
                "peak_concurrency": dict(self._peak_concurrency),
                "scale_events_count": {
                    ex_id: len(events) for ex_id, events in self._scale_events.items()
                },
                "snapshots_count": {
                    ex_id: len(snapshots) for ex_id, snapshots in self._concurrency_snapshots.items()
                },
            }
            return summary

    async def reset(self, exchange_id: ExchangeId | None = None) -> None:
        """Reset metrics. If exchange_id provided, reset only that exchange."""
        async with self._lock:
            if exchange_id:
                self._scale_events.pop(exchange_id, None)
                self._concurrency_snapshots.pop(exchange_id, None)
                self._peak_concurrency.pop(exchange_id, None)
            else:
                self._scale_events.clear()
                self._concurrency_snapshots.clear()
                self._peak_concurrency.clear()


# Global metrics instance
_metrics: MetricsCollector | None = None


def get_metrics() -> MetricsCollector:
    """Get or create the global metrics collector."""
    global _metrics
    if _metrics is None:
        _metrics = MetricsCollector()
    return _metrics


def reset_metrics() -> None:
    """Reset the global metrics collector."""
    global _metrics
    _metrics = None


def get_metrics_text_summary() -> str:
    """Get a human-readable text summary of all metrics (sync, for CLI/logs)."""
    import asyncio
    
    try:
        loop = asyncio.get_running_loop()
        if loop.is_running():
            return "[metrics] Running in async context - use async API or check UI"
    except RuntimeError:
        pass
    
    try:
        metrics = get_metrics()
        summary = asyncio.run(metrics.get_metrics_summary())
        
        lines = ["=== WebSocket Fetcher Metrics ==="]
        
        peak_conc = summary.get("peak_concurrency", {})
        if peak_conc:
            lines.append("Peak Concurrency by Exchange:")
            for ex_id, peak in peak_conc.items():
                lines.append(f"  {ex_id}: {peak}")
        
        scale_counts = summary.get("scale_events_count", {})
        if scale_counts:
            lines.append("Scale Events by Exchange:")
            for ex_id, count in scale_counts.items():
                lines.append(f"  {ex_id}: {count}")
        
        if not peak_conc and not scale_counts:
            lines.append("No metrics recorded yet.")
        
        return "\n".join(lines)
    except Exception as exc:
        return f"[metrics] Error getting summary: {exc}"
