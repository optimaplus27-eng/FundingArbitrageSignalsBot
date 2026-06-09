"""Signal engine: pairwise exchange comparison and top-N selection."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from src.core.pnl_calculator import calculate_pnl
from src.data.models import ArbitrageSignal
from src.data.pipeline import calculate_metrics


class SignalEngineConfig(BaseModel):
    """Runtime parameters for signal generation."""

    trade_amount_per_leg: float = Field(default=10000.0, gt=0.0)
    liquidity_threshold: float = Field(default=0.1, ge=0.0)
    top_n: int = Field(default=10, ge=1, le=100)


class SignalEngine:
    """Build top-N funding arbitrage signals from a metrics DataFrame."""

    def __init__(self, config: SignalEngineConfig | None = None) -> None:
        self.config = config or SignalEngineConfig()

    def generate_signals(
        self,
        metrics_df: pd.DataFrame,
        active_exchange_ids: Sequence[str] | None = None,
        source_status: dict[str, str] | None = None,
    ) -> list[ArbitrageSignal]:
        """Compare all active exchange pairs per symbol and return top signals.

        Args:
            metrics_df: DataFrame with symbol, exchange_id, funding_rate, mark_price,
                commission, liquidity_score columns (from pipeline).
            active_exchange_ids: Optional whitelist of exchanges.
            source_status: Optional UI source indicators per exchange.

        Returns:
            Up to ``top_n`` ArbitrageSignal sorted by net_profit descending.
        """
        if metrics_df.empty:
            return []

        df = metrics_df.copy()
        if active_exchange_ids is not None:
            allowed = set(active_exchange_ids)
            df = df[df["exchange_id"].isin(allowed)]

        if "liquidity_score" not in df.columns:
            df = calculate_metrics(df)

        candidates: list[ArbitrageSignal] = []
        status = source_status or {}

        for symbol, group in df.groupby("symbol"):
            rows = group.to_dict(orient="records")
            for leg_a, leg_b in itertools.combinations(rows, 2):
                signal = self.compare_pair_from_rows(leg_a, leg_b, status)
                if signal is not None:
                    candidates.append(signal)

        filtered = [
            s
            for s in candidates
            if (s.liquidity_score >= self.config.liquidity_threshold or s.liquidity_score == 0.0) and s.net_profit > 0
        ]
        filtered.sort(key=lambda s: s.net_profit, reverse=True)

        seen_symbols: set[str] = set()
        top: list[ArbitrageSignal] = []
        for signal in filtered:
            if signal.symbol in seen_symbols:
                continue
            seen_symbols.add(signal.symbol)
            top.append(signal)
            if len(top) >= self.config.top_n:
                break
        return top

    def compare_pair_from_rows(
        self,
        row_a: dict[str, Any],
        row_b: dict[str, Any],
        source_status: dict[str, str] | None = None,
    ) -> ArbitrageSignal | None:
        """Compare two pipeline rows for the same symbol."""
        symbol = str(row_a.get("symbol", row_b.get("symbol", "")))
        if symbol != str(row_b.get("symbol", "")):
            return None

        d1 = self._row_to_leg(row_a)
        d2 = self._row_to_leg(row_b)
        return self.compare_pair_dicts(symbol, d1, d2, row_a, row_b, source_status)

    def compare_pair(
        self,
        leg_a: dict[str, Any],
        leg_b: dict[str, Any],
        *,
        symbol: str,
        liquidity_score: float = 0.0,
        source_status: dict[str, str] | None = None,
    ) -> ArbitrageSignal | None:
        """Compare two leg dicts and return signal if spread is non-zero."""
        return self.compare_pair_dicts(
            symbol,
            leg_a,
            leg_b,
            {"liquidity_score": liquidity_score},
            {"liquidity_score": liquidity_score},
            source_status,
        )

    def compare_pair_dicts(
        self,
        symbol: str,
        d1: dict[str, Any],
        d2: dict[str, Any],
        meta_a: dict[str, Any],
        meta_b: dict[str, Any],
        source_status: dict[str, str] | None = None,
    ) -> ArbitrageSignal | None:
        """Internal pair comparison using calculate_pnl."""
        pnl = calculate_pnl(self.config.trade_amount_per_leg, d1, d2)
        if pnl["spread_fund"] == 0.0:
            return None

        liquidity = min(
            float(meta_a.get("liquidity_score", 0.0) or 0.0),
            float(meta_b.get("liquidity_score", 0.0) or 0.0),
        )
        status = source_status or {}
        leg_status = {
            pnl["leg_long_exchange"]: status.get(pnl["leg_long_exchange"], "unknown"),
            pnl["leg_short_exchange"]: status.get(pnl["leg_short_exchange"], "unknown"),
        }

        # Get funding timing info
        funding_interval = int(meta_a.get("funding_interval_minutes", 480))
        next_funding_long = meta_a.get("next_funding_time")
        next_funding_short = meta_b.get("next_funding_time")

        return ArbitrageSignal(
            symbol=symbol,
            leg_long_exchange=pnl["leg_long_exchange"],
            leg_short_exchange=pnl["leg_short_exchange"],
            funding_rate_long=pnl["funding_rate_long"],
            funding_rate_short=pnl["funding_rate_short"],
            spread_fund=pnl["spread_fund"],
            net_profit=pnl["net_profit"],
            pnl_pct=pnl["pnl_pct"],
            capital=pnl["capital"],
            total_commissions=pnl["total_commissions"],
            liquidity_score=liquidity,
            source_status=leg_status,
            funding_interval_minutes=funding_interval,
            next_funding_long_time=next_funding_long,
            next_funding_short_time=next_funding_short,
        )

    @staticmethod
    def _row_to_leg(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "exchange_id": str(row["exchange_id"]),
            "funding_rate": float(row["funding_rate"]),
            "mark_price": float(row["mark_price"]),
            "commission": float(row.get("commission", 0.0)),
        }