"""Shared filtering and sorting for arbitrage signals (Home + orchestrator)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.data.models import ArbitrageSignal

TOP_N_ALL = 0


def slice_for_display(
    signals: list[ArbitrageSignal],
    top_n: int,
) -> list[ArbitrageSignal]:
    """Return display slice; top_n=0 (All) returns full list."""
    if top_n == TOP_N_ALL:
        return list(signals)
    return signals[:top_n]


FUNDING_TIME_HOURS: dict[str, int | None] = {
    "All signals": None,
    "1h": 1,
    "4h": 4,
    "8h": 8,
}


def filter_positive_pnl(
    signals: list[ArbitrageSignal],
    *,
    enabled: bool = True,
) -> list[ArbitrageSignal]:
    """Keep only signals with PNL > 0 when enabled."""
    if not enabled:
        return list(signals)
    return [sig for sig in signals if sig.pnl_pct > 0]


def filter_by_min_net_profit(
    signals: list[ArbitrageSignal],
    *,
    min_net_profit: float = 0.0,
) -> list[ArbitrageSignal]:
    """Keep signals with net profit above threshold (USDT). 0 = disabled."""
    if min_net_profit <= 0:
        return list(signals)
    return [sig for sig in signals if sig.net_profit > min_net_profit]


def sort_signals_by_pnl(
    signals: list[ArbitrageSignal],
) -> list[ArbitrageSignal]:
    """Sort by highest PNL only."""
    return sorted(signals, key=lambda s: s.pnl_pct, reverse=True)


def _earliest_funding_time(sig: ArbitrageSignal) -> datetime | None:
    """Nearest funding across both legs."""
    times = [t for t in (sig.next_funding_long_time, sig.next_funding_short_time) if t is not None]
    if not times:
        return None
    return min(times)


def filter_by_funding_time(
    signals: list[ArbitrageSignal],
    max_hours: int | None,
    *,
    now: datetime | None = None,
) -> list[ArbitrageSignal]:
    """Keep signals whose next funding is within max_hours. None = no filter."""
    if max_hours is None:
        return list(signals)

    reference = now or datetime.now(timezone.utc)
    result: list[ArbitrageSignal] = []
    for sig in signals:
        funding_time = _earliest_funding_time(sig)
        if funding_time is None:
            continue
        time_to_funding = (funding_time - reference).total_seconds() / 3600
        if time_to_funding <= max_hours:
            result.append(sig)
    return result


def sort_signals_by_funding_and_pnl(
    signals: list[ArbitrageSignal],
    *,
    now: datetime | None = None,
) -> list[ArbitrageSignal]:
    """Sort: within 1h first, then nearest funding, then highest PNL."""
    reference = now or datetime.now(timezone.utc)

    def sort_key(sig: ArbitrageSignal) -> tuple[int, float, float]:
        funding_time = _earliest_funding_time(sig)
        if funding_time is None:
            return (1, float("inf"), -sig.pnl_pct)
        time_to_funding = max((funding_time - reference).total_seconds() / 3600, 0.0)
        within_1h = 0 if time_to_funding <= 1 else 1
        return (within_1h, time_to_funding, -sig.pnl_pct)

    return sorted(signals, key=sort_key)


def sort_signals(
    signals: list[ArbitrageSignal],
    *,
    sort_by_funding_first: bool = True,
    now: datetime | None = None,
) -> list[ArbitrageSignal]:
    if sort_by_funding_first:
        return sort_signals_by_funding_and_pnl(signals, now=now)
    return sort_signals_by_pnl(signals)


def apply_home_filters(
    signals: list[ArbitrageSignal],
    *,
    min_net_profit: float = 0.0,
    require_positive_pnl: bool = False,
    funding_time_filter: str = "All signals",
    now: datetime | None = None,
) -> list[ArbitrageSignal]:
    """Apply PNL and funding-time filters (UI Home panel defaults)."""
    filtered = filter_positive_pnl(signals, enabled=require_positive_pnl)
    filtered = filter_by_min_net_profit(filtered, min_net_profit=min_net_profit)
    max_hours = FUNDING_TIME_HOURS.get(funding_time_filter)
    return filter_by_funding_time(filtered, max_hours, now=now)


def prepare_home_filtered_signals(
    signals: list[ArbitrageSignal],
    *,
    min_net_profit: float = 0.0,
    require_positive_pnl: bool = False,
    funding_time_filter: str = "All signals",
    sort_by_funding_first: bool = True,
    now: datetime | None = None,
) -> list[ArbitrageSignal]:
    """Filter and sort all signals for CSV/notifications (no top_n cap)."""
    filtered = apply_home_filters(
        signals,
        min_net_profit=min_net_profit,
        require_positive_pnl=require_positive_pnl,
        funding_time_filter=funding_time_filter,
        now=now,
    )
    return sort_signals(filtered, sort_by_funding_first=sort_by_funding_first, now=now)


def prepare_home_display_signals(
    signals: list[ArbitrageSignal],
    *,
    top_n: int,
    min_net_profit: float = 0.0,
    require_positive_pnl: bool = False,
    funding_time_filter: str = "All signals",
    sort_by_funding_first: bool = True,
    now: datetime | None = None,
) -> list[ArbitrageSignal]:
    """Filter, sort, and limit signals for Home table (top_n=0 → All)."""
    return slice_for_display(
        prepare_home_filtered_signals(
            signals,
            min_net_profit=min_net_profit,
            require_positive_pnl=require_positive_pnl,
            funding_time_filter=funding_time_filter,
            sort_by_funding_first=sort_by_funding_first,
            now=now,
        ),
        top_n,
    )
