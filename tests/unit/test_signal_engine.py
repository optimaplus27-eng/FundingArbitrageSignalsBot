"""Unit tests for signal engine."""

import pandas as pd

from src.core.signal_engine import SignalEngine, SignalEngineConfig


def _metrics_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "symbol": ["BTC/USDT", "BTC/USDT", "ETH/USDT", "ETH/USDT"],
            "exchange_id": ["binance", "bybit", "binance", "bybit"],
            "funding_rate": [0.0001, 0.0009, 0.0002, 0.0007],
            "mark_price": [65000.0, 65100.0, 3000.0, 3010.0],
            "commission": [0.0004, 0.0006, 0.0004, 0.0006],
            "open_interest": [1000.0, 2000.0, 500.0, 800.0],
            "volume_24h": [500.0, 1000.0, 250.0, 400.0],
            "liquidity_score": [2.0, 2.0, 2.0, 2.0],
        }
    )


def test_generate_signals_returns_profitable_top() -> None:
    engine = SignalEngine(
        SignalEngineConfig(trade_amount_per_leg=10000.0, liquidity_threshold=0.1, top_n=2)
    )
    signals = engine.generate_signals(_metrics_df(), active_exchange_ids=["binance", "bybit"])
    assert len(signals) <= 2
    assert all(s.net_profit > 0 for s in signals)
    assert all(s.liquidity_score > 0.1 for s in signals)
    profits = [s.net_profit for s in signals]
    assert profits == sorted(profits, reverse=True)


def test_generate_signals_respects_exchange_filter() -> None:
    engine = SignalEngine()
    signals = engine.generate_signals(_metrics_df(), active_exchange_ids=["binance"])
    assert signals == []


def test_no_duplicate_symbols_in_top() -> None:
    engine = SignalEngine(SignalEngineConfig(top_n=10, liquidity_threshold=0.0))
    df = pd.concat([_metrics_df(), _metrics_df()], ignore_index=True)
    signals = engine.generate_signals(df)
    symbols = [s.symbol for s in signals]
    assert len(symbols) == len(set(symbols))


def test_compare_pair_returns_none_on_equal_rates() -> None:
    engine = SignalEngine()
    leg = {
        "exchange_id": "binance",
        "funding_rate": 0.0005,
        "mark_price": 65000.0,
        "commission": 0.0004,
    }
    assert engine.compare_pair(leg, leg, symbol="BTC/USDT") is None