"""Unit tests for PNL calculator."""

import pytest

from src.core.pnl_calculator import calculate_pnl


def test_leg_assignment_lower_rate_is_long() -> None:
    d1 = {
        "exchange_id": "binance",
        "funding_rate": 0.0001,
        "mark_price": 65000.0,
        "commission": 0.0004,
    }
    d2 = {
        "exchange_id": "bybit",
        "funding_rate": 0.0008,
        "mark_price": 65100.0,
        "commission": 0.0006,
    }
    result = calculate_pnl(10000.0, d1, d2)
    assert result["leg_long_exchange"] == "binance"
    assert result["leg_short_exchange"] == "bybit"
    assert result["spread_fund"] == pytest.approx(0.0007)


def test_leg_assignment_swaps_when_d1_higher() -> None:
    d1 = {
        "exchange_id": "okx",
        "funding_rate": 0.001,
        "mark_price": 65000.0,
        "commission": 0.0005,
    }
    d2 = {
        "exchange_id": "binance",
        "funding_rate": 0.0002,
        "mark_price": 65000.0,
        "commission": 0.0004,
    }
    result = calculate_pnl(10000.0, d1, d2)
    assert result["leg_long_exchange"] == "binance"
    assert result["leg_short_exchange"] == "okx"


def test_net_profit_is_rounded_integer() -> None:
    d1 = {
        "exchange_id": "a",
        "funding_rate": 0.0,
        "mark_price": 100.0,
        "commission": 0.0,
    }
    d2 = {
        "exchange_id": "b",
        "funding_rate": 0.001,
        "mark_price": 100.0,
        "commission": 0.0,
    }
    result = calculate_pnl(10000.0, d1, d2)
    assert result["net_profit"] == float(round(result["net_profit"]))
    assert result["net_profit"] == 10.0


def test_pnl_pct_classic_roi() -> None:
    d1 = {
        "exchange_id": "a",
        "funding_rate": 0.0,
        "mark_price": 100.0,
        "commission": 0.0,
    }
    d2 = {
        "exchange_id": "b",
        "funding_rate": 0.001,
        "mark_price": 100.0,
        "commission": 0.0,
    }
    result = calculate_pnl(10000.0, d1, d2)
    assert result["capital"] == 20000.0
    assert result["pnl_pct"] == pytest.approx((10.0 / 20000.0) * 100)


def test_commissions_doubled_for_open_close() -> None:
    d1 = {
        "exchange_id": "a",
        "funding_rate": 0.0,
        "mark_price": 100.0,
        "commission": 0.001,
    }
    d2 = {
        "exchange_id": "b",
        "funding_rate": 0.0,
        "mark_price": 100.0,
        "commission": 0.001,
    }
    result = calculate_pnl(10000.0, d1, d2)
    one_leg_fee = 100.0 * (10000.0 / 100.0) * 0.001
    assert result["total_commissions"] == pytest.approx(one_leg_fee * 2 * 2)