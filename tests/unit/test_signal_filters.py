"""Unit tests for shared signal filter/sort module."""

from datetime import datetime, timezone, timedelta

from src.core.signal_filters import (
    apply_home_filters,
    filter_by_funding_time,
    filter_positive_pnl,
    sort_signals_by_funding_and_pnl,
)
from src.data.models import ArbitrageSignal


def create_test_signal(
    symbol: str = "BTC/USDT",
    pnl_pct: float = 1.0,
    net_profit: float = 10.0,
    next_funding_minutes: int = 480,
) -> ArbitrageSignal:
    now = datetime.now(timezone.utc)
    return ArbitrageSignal(
        symbol=symbol,
        leg_long_exchange="binance",
        leg_short_exchange="bybit",
        funding_rate_long=0.0001,
        funding_rate_short=0.00005,
        spread_fund=0.00005,
        net_profit=net_profit,
        pnl_pct=pnl_pct,
        capital=10000.0,
        total_commissions=10.0,
        liquidity_score=0.5,
        source_status={"binance": "ok", "bybit": "ok"},
        funding_interval_minutes=480,
        next_funding_long_time=now + timedelta(minutes=next_funding_minutes),
        next_funding_short_time=now + timedelta(minutes=next_funding_minutes + 5),
    )


class TestFilterPositivePnl:
    def test_keeps_positive_only(self) -> None:
        signals = [
            create_test_signal(symbol="BTC/USDT", pnl_pct=1.5),
            create_test_signal(symbol="ETH/USDT", pnl_pct=-0.5),
            create_test_signal(symbol="SOL/USDT", pnl_pct=0.8),
            create_test_signal(symbol="XRP/USDT", pnl_pct=0.0),
        ]
        filtered = filter_positive_pnl(signals, enabled=True)
        assert len(filtered) == 2
        assert all(sig.pnl_pct > 0 for sig in filtered)

    def test_disabled_returns_all(self) -> None:
        signals = [
            create_test_signal(symbol="BTC/USDT", pnl_pct=1.5),
            create_test_signal(symbol="ETH/USDT", pnl_pct=-0.5),
        ]
        assert len(filter_positive_pnl(signals, enabled=False)) == 2

    def test_empty_list(self) -> None:
        assert filter_positive_pnl([], enabled=True) == []


class TestFilterByFundingTime:
    def test_within_1_hour(self) -> None:
        now = datetime.now(timezone.utc)
        signals = [
            create_test_signal(symbol="BTC/USDT", next_funding_minutes=30),
            create_test_signal(symbol="ETH/USDT", next_funding_minutes=90),
        ]
        filtered = filter_by_funding_time(signals, max_hours=1, now=now)
        assert len(filtered) == 1
        assert filtered[0].symbol == "BTC/USDT"

    def test_within_4_hours(self) -> None:
        now = datetime.now(timezone.utc)
        signals = [
            create_test_signal(symbol="BTC/USDT", next_funding_minutes=60),
            create_test_signal(symbol="ETH/USDT", next_funding_minutes=180),
            create_test_signal(symbol="SOL/USDT", next_funding_minutes=200),
            create_test_signal(symbol="XRP/USDT", next_funding_minutes=300),
        ]
        filtered = filter_by_funding_time(signals, max_hours=4, now=now)
        assert len(filtered) == 3
        assert "XRP/USDT" not in [s.symbol for s in filtered]

    def test_none_max_hours_returns_all(self) -> None:
        signals = [create_test_signal(), create_test_signal(symbol="ETH/USDT")]
        assert len(filter_by_funding_time(signals, max_hours=None)) == 2

    def test_excludes_none_funding_time(self) -> None:
        now = datetime.now(timezone.utc)
        signals = [
            create_test_signal(symbol="BTC/USDT", next_funding_minutes=60),
            ArbitrageSignal(
                symbol="ETH/USDT",
                leg_long_exchange="binance",
                leg_short_exchange="bybit",
                funding_rate_long=0.0001,
                funding_rate_short=0.00005,
                spread_fund=0.00005,
                net_profit=10.0,
                pnl_pct=1.5,
                capital=10000.0,
                total_commissions=10.0,
                liquidity_score=0.5,
                source_status={},
                funding_interval_minutes=480,
                next_funding_long_time=None,
                next_funding_short_time=None,
            ),
        ]
        filtered = filter_by_funding_time(signals, max_hours=4, now=now)
        assert len(filtered) == 1
        assert filtered[0].symbol == "BTC/USDT"


class TestSortSignals:
    def test_sort_by_funding_time_within_1h(self) -> None:
        now = datetime.now(timezone.utc)
        signals = [
            create_test_signal(symbol="BTC/USDT", pnl_pct=1.0, next_funding_minutes=120),
            create_test_signal(symbol="ETH/USDT", pnl_pct=1.0, next_funding_minutes=30),
            create_test_signal(symbol="SOL/USDT", pnl_pct=1.0, next_funding_minutes=60),
        ]
        sorted_signals = sort_signals_by_funding_and_pnl(signals, now=now)
        assert [s.symbol for s in sorted_signals] == [
            "ETH/USDT",
            "SOL/USDT",
            "BTC/USDT",
        ]

    def test_sort_by_pnl_when_funding_equal(self) -> None:
        now = datetime.now(timezone.utc)
        funding_at = now + timedelta(minutes=60)
        signals = []
        for symbol, pnl in [("BTC/USDT", 1.0), ("ETH/USDT", 2.5), ("SOL/USDT", 1.8)]:
            signals.append(
                ArbitrageSignal(
                    symbol=symbol,
                    leg_long_exchange="binance",
                    leg_short_exchange="bybit",
                    funding_rate_long=0.0001,
                    funding_rate_short=0.00005,
                    spread_fund=0.00005,
                    net_profit=pnl * 10,
                    pnl_pct=pnl,
                    capital=10000.0,
                    total_commissions=10.0,
                    liquidity_score=0.5,
                    source_status={"binance": "ok", "bybit": "ok"},
                    funding_interval_minutes=480,
                    next_funding_long_time=funding_at,
                    next_funding_short_time=funding_at,
                )
            )
        sorted_signals = sort_signals_by_funding_and_pnl(signals, now=now)
        assert [s.pnl_pct for s in sorted_signals] == [2.5, 1.8, 1.0]


class TestFilterMinNetProfit:
    def test_filters_by_usdt_threshold(self) -> None:
        signals = [
            create_test_signal(symbol="BTC/USDT", pnl_pct=1.5, net_profit=15.0),
            create_test_signal(symbol="ETH/USDT", pnl_pct=0.5, net_profit=5.0),
        ]
        from src.core.signal_filters import filter_by_min_net_profit

        filtered = filter_by_min_net_profit(signals, min_net_profit=10.0)
        assert len(filtered) == 1
        assert filtered[0].symbol == "BTC/USDT"


class TestApplyHomeFilters:
    def test_combined_pnl_and_funding(self) -> None:
        signals = [
            create_test_signal(symbol="BTC/USDT", pnl_pct=1.5, next_funding_minutes=30),
            create_test_signal(symbol="ETH/USDT", pnl_pct=-0.5, next_funding_minutes=30),
            create_test_signal(symbol="SOL/USDT", pnl_pct=0.8, next_funding_minutes=300),
        ]
        filtered = apply_home_filters(
            signals,
            require_positive_pnl=True,
            funding_time_filter="4h",
        )
        assert len(filtered) == 1
        assert filtered[0].symbol == "BTC/USDT"

    def test_all_signals_funding_option(self) -> None:
        signals = [
            create_test_signal(symbol="BTC/USDT", pnl_pct=1.0, next_funding_minutes=30),
            create_test_signal(symbol="ETH/USDT", pnl_pct=1.5, next_funding_minutes=500),
        ]
        filtered = apply_home_filters(
            signals,
            min_net_profit=0.0,
            require_positive_pnl=False,
            funding_time_filter="All signals",
        )
        assert len(filtered) == 2
