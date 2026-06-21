"""Shared signal generation pipeline: metrics → all symbols → filter → sort."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd

from src.core.signal_engine import SignalEngine, SignalEngineConfig
from src.core.signal_filters import prepare_home_filtered_signals
from src.data.models import ArbitrageSignal


@dataclass
class SignalFilterOptions:
    """Home/Orchestrator filter defaults (PNL + funding time + sort)."""

    min_net_profit: float = 0.0
    require_positive_pnl: bool = True
    funding_time_filter: str = "All signals"
    sort_by_funding_first: bool = True


def build_filtered_signals(
    metrics_df: pd.DataFrame,
    *,
    trade_amount_per_leg: float,
    liquidity_threshold: float,
    active_exchange_ids: Sequence[str],
    source_status: dict[str, str] | None = None,
    filter_options: SignalFilterOptions | None = None,
) -> list[ArbitrageSignal]:
    """Generate best signal per symbol, apply filters, return sorted list."""
    engine = SignalEngine(
        SignalEngineConfig(
            trade_amount_per_leg=trade_amount_per_leg,
            liquidity_threshold=liquidity_threshold,
        )
    )
    generated = engine.generate_all_symbol_signals(
        metrics_df,
        active_exchange_ids=active_exchange_ids,
        source_status=source_status,
    )
    options = filter_options or SignalFilterOptions()
    return prepare_home_filtered_signals(
        generated,
        min_net_profit=options.min_net_profit,
        require_positive_pnl=options.require_positive_pnl,
        funding_time_filter=options.funding_time_filter,
        sort_by_funding_first=options.sort_by_funding_first,
    )
