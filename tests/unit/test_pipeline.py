"""Tests for data pipeline."""

import pandas as pd
import pytest

from src.data.pipeline import calculate_metrics, normalize_and_group, validate_raw_data


def test_validate_raw_data_drops_invalid() -> None:
    df = pd.DataFrame(
        {
            "exchange_id": ["binance", "bybit"],
            "symbol": ["BTCUSDT", "ETH/USDT"],
            "funding_rate": [0.0001, 5.0],
            "mark_price": [65000.0, 3000.0],
        }
    )
    out = validate_raw_data(df)
    assert len(out) == 1
    assert out.iloc[0]["symbol"] == "BTCUSDT"


def test_normalize_unifies_symbol() -> None:
    df = pd.DataFrame(
        {
            "exchange_id": ["binance"],
            "symbol": ["BTCUSDT"],
            "funding_rate": [0.0001],
            "mark_price": [65000.0],
            "open_interest": [100.0],
            "volume_24h": [50.0],
        }
    )
    valid = validate_raw_data(df)
    out = normalize_and_group(valid)
    assert out.iloc[0]["symbol"] == "BTC/USDT"


def test_calculate_metrics_adds_columns() -> None:
    df = pd.DataFrame(
        {
            "symbol": ["BTC/USDT", "BTC/USDT"],
            "exchange_id": ["binance", "bybit"],
            "funding_rate": [0.0001, 0.0005],
            "mark_price": [65000.0, 65100.0],
            "open_interest": [1000.0, 2000.0],
            "volume_24h": [500.0, 1000.0],
        }
    )
    out = calculate_metrics(df)
    assert "liquidity_score" in out.columns
    assert "stability_index" in out.columns
    assert out["liquidity_score"].iloc[0] == pytest.approx(2.0)