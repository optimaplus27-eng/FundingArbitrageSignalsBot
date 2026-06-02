"""Tests for pre_output_validation."""

from datetime import datetime, timezone

import pytest

from src.data.models import ArbitrageSignal
from src.output.validator import pre_output_validation


def _signal(
    symbol: str = "BTC/USDT",
    net_profit: float = 50.0,
    pnl_pct: float = 0.25,
    spread: float = 0.0004,
) -> ArbitrageSignal:
    return ArbitrageSignal(
        symbol=symbol,
        leg_long_exchange="binance",
        leg_short_exchange="bybit",
        funding_rate_long=0.0001,
        funding_rate_short=0.0005,
        spread_fund=spread,
        net_profit=net_profit,
        pnl_pct=pnl_pct,
        capital=20000.0,
        total_commissions=10.0,
        liquidity_score=1.5,
        created_at=datetime(2026, 5, 31, tzinfo=timezone.utc),
    )


def test_pre_output_validation_ok() -> None:
    signals = [_signal(), _signal(symbol="ETH/USDT")]
    assert pre_output_validation(signals) is True


def test_pre_output_validation_rejects_empty() -> None:
    assert pre_output_validation([]) is False


def test_pre_output_validation_rejects_non_positive_pnl() -> None:
    assert pre_output_validation([_signal(net_profit=0.0)]) is False
    assert pre_output_validation([_signal(pnl_pct=0.0)]) is False


def test_pre_output_validation_rejects_duplicate_symbols() -> None:
    assert pre_output_validation([_signal(), _signal()]) is False


def test_pre_output_validation_rejects_zero_spread() -> None:
    with pytest.raises(ValueError):
        _signal(spread=0.0)