"""Signal engine: pairwise exchange comparison and top-N selection."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from src.core.pnl_calculator import calculate_pnl
from src.data.funding_time import resolve_next_funding_time
from src.data.models import ArbitrageSignal
from src.data.pipeline import calculate_metrics


class SignalEngineConfig(BaseModel):
    """Runtime parameters for signal generation."""

    trade_amount_per_leg: float = Field(default=10000.0, gt=0.0)
    liquidity_threshold: float = Field(default=0.1, ge=0.0)
    top_n: int = Field(default=10, ge=1, le=100)


class SignalEngine:
    """Build funding arbitrage signals from a metrics DataFrame."""

    def __init__(self, config: SignalEngineConfig | None = None) -> None:
        self.config = config or SignalEngineConfig()

    def generate_signals(
        self,
        metrics_df: pd.DataFrame,
        active_exchange_ids: Sequence[str] | None = None,
        source_status: dict[str, str] | None = None,
    ) -> list[ArbitrageSignal]:
        """Compare exchange pairs and return up to ``top_n`` best signals (one per symbol).

        Args:
            metrics_df: DataFrame with symbol, exchange_id, funding_rate, mark_price,
                commission, liquidity_score columns (from pipeline).
            active_exchange_ids: Optional whitelist of exchanges.
            source_status: Optional UI source indicators per exchange.

        Returns:
            Up to ``top_n`` ArbitrageSignal sorted by net_profit descending.
        """
        all_signals = self.generate_all_symbol_signals(
            metrics_df,
            active_exchange_ids=active_exchange_ids,
            source_status=source_status,
        )
        return all_signals[: self.config.top_n]

    def generate_all_symbol_signals(
        self,
        metrics_df: pd.DataFrame,
        active_exchange_ids: Sequence[str] | None = None,
        source_status: dict[str, str] | None = None,
    ) -> list[ArbitrageSignal]:
        """Return the best profitable signal for every symbol (no global top_n cap).

        Only symbols present on at least two enabled exchanges can produce a signal.
        """
        candidates = self._collect_pair_candidates(
            metrics_df,
            active_exchange_ids=active_exchange_ids,
            source_status=source_status,
        )
        return self._best_signal_per_symbol(candidates)

    def _collect_pair_candidates(
        self,
        metrics_df: pd.DataFrame,
        active_exchange_ids: Sequence[str] | None = None,
        source_status: dict[str, str] | None = None,
    ) -> list[ArbitrageSignal]:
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

        for _symbol, group in df.groupby("symbol"):
            rows = group.to_dict(orient="records")
            if len(rows) < 2:
                continue
            for leg_a, leg_b in itertools.combinations(rows, 2):
                signal = self.compare_pair_from_rows(leg_a, leg_b, status)
                if signal is not None:
                    candidates.append(signal)

        return [
            s
            for s in candidates
            if (
                s.liquidity_score >= self.config.liquidity_threshold
                or s.liquidity_score == 0.0
            )
        ]

    @staticmethod
    def _best_signal_per_symbol(candidates: list[ArbitrageSignal]) -> list[ArbitrageSignal]:
        best_by_symbol: dict[str, ArbitrageSignal] = {}
        for signal in candidates:
            existing = best_by_symbol.get(signal.symbol)
            if existing is None or signal.net_profit > existing.net_profit:
                best_by_symbol[signal.symbol] = signal
        return sorted(best_by_symbol.values(), key=lambda s: s.net_profit, reverse=True)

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

        meta_by_exchange = {
            str(meta_a.get("exchange_id", "")): meta_a,
            str(meta_b.get("exchange_id", "")): meta_b,
        }
        long_meta = meta_by_exchange.get(pnl["leg_long_exchange"], meta_a)
        short_meta = meta_by_exchange.get(pnl["leg_short_exchange"], meta_b)
        funding_interval_raw = long_meta.get("funding_interval_minutes", 480)
        funding_interval = (
            480 if pd.isna(funding_interval_raw) else int(funding_interval_raw)
        )
        short_interval_raw = short_meta.get("funding_interval_minutes", funding_interval)
        short_interval = (
            funding_interval
            if pd.isna(short_interval_raw)
            else int(short_interval_raw)
        )
        next_funding_long = resolve_next_funding_time(
            self._none_if_missing(long_meta.get("next_funding_time")),
            funding_interval,
        )
        next_funding_short = resolve_next_funding_time(
            self._none_if_missing(short_meta.get("next_funding_time")),
            short_interval,
        )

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

    @staticmethod
    def _none_if_missing(value: Any) -> Any:
        return None if pd.isna(value) else value
