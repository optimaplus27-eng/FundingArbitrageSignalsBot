"""Tests for generate_all_symbol_signals (one best signal per symbol)."""

import pandas as pd

from src.core.signal_engine import SignalEngine, SignalEngineConfig


def _metrics_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "symbol": ["BTC/USDT", "BTC/USDT", "ETH/USDT", "ETH/USDT"],
            "exchange_id": ["binance", "bybit", "binance", "bybit"],
            "funding_rate": [0.0001, 0.0009, 0.0002, 0.0007],
            "mark_price": [65000.0, 65100.0, 3000.0, 3010.0],
            "commission": [0.0, 0.0, 0.0, 0.0],
            "open_interest": [1000.0, 2000.0, 500.0, 800.0],
            "volume_24h": [500.0, 1000.0, 250.0, 400.0],
            "liquidity_score": [2.0, 2.0, 2.0, 2.0],
        }
    )


def _multi_symbol_metrics(symbols: list[str]) -> pd.DataFrame:
    rows: list[dict] = []
    for i, symbol in enumerate(symbols):
        spread = 0.0005 * (i + 1)
        rows.extend(
            [
                {
                    "symbol": symbol,
                    "exchange_id": "binance",
                    "funding_rate": 0.0001,
                    "mark_price": 1000.0 + i,
                    "commission": 0.0,
                    "open_interest": 1000.0,
                    "volume_24h": 500.0,
                    "liquidity_score": 2.0,
                },
                {
                    "symbol": symbol,
                    "exchange_id": "bybit",
                    "funding_rate": 0.0001 + spread,
                    "mark_price": 1001.0 + i,
                    "commission": 0.0,
                    "open_interest": 2000.0,
                    "volume_24h": 1000.0,
                    "liquidity_score": 2.0,
                },
            ]
        )
    return pd.DataFrame(rows)


def test_generate_all_symbol_signals_one_per_symbol() -> None:
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "DOGE/USDT"]
    engine = SignalEngine(
        SignalEngineConfig(trade_amount_per_leg=10000.0, liquidity_threshold=0.1, top_n=2)
    )
    signals = engine.generate_all_symbol_signals(
        _multi_symbol_metrics(symbols),
        active_exchange_ids=["binance", "bybit"],
    )
    assert len(signals) == 5
    assert len({s.symbol for s in signals}) == 5
    assert all(s.net_profit > 0 for s in signals)


def test_generate_all_not_limited_by_top_n() -> None:
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "DOGE/USDT"]
    engine = SignalEngine(SignalEngineConfig(top_n=2, liquidity_threshold=0.0))
    df = _multi_symbol_metrics(symbols)
    all_signals = engine.generate_all_symbol_signals(df)
    top_signals = engine.generate_signals(df)
    assert len(all_signals) == 5
    assert len(top_signals) == 2


def test_generate_all_respects_exchange_filter() -> None:
    engine = SignalEngine()
    signals = engine.generate_all_symbol_signals(
        _metrics_df(),
        active_exchange_ids=["binance"],
    )
    assert signals == []


def test_generate_all_skips_single_exchange_symbol() -> None:
    df = pd.DataFrame(
        {
            "symbol": ["BTC/USDT", "BTC/USDT", "ETH/USDT"],
            "exchange_id": ["binance", "bybit", "binance"],
            "funding_rate": [0.0001, 0.0009, 0.0002],
            "mark_price": [65000.0, 65100.0, 3000.0],
            "commission": [0.0, 0.0, 0.0],
            "open_interest": [1000.0, 2000.0, 500.0],
            "volume_24h": [500.0, 1000.0, 250.0],
            "liquidity_score": [2.0, 2.0, 2.0],
        }
    )
    engine = SignalEngine(SignalEngineConfig(liquidity_threshold=0.0))
    signals = engine.generate_all_symbol_signals(df)
    assert len(signals) == 1
    assert signals[0].symbol == "BTC/USDT"


def test_generate_all_picks_best_pair_per_symbol() -> None:
    df = pd.DataFrame(
        {
            "symbol": [
                "BTC/USDT",
                "BTC/USDT",
                "BTC/USDT",
            ],
            "exchange_id": ["binance", "bybit", "okx"],
            "funding_rate": [0.0001, 0.0009, 0.0005],
            "mark_price": [65000.0, 65100.0, 65050.0],
            "commission": [0.0, 0.0, 0.0],
            "open_interest": [1000.0, 2000.0, 1500.0],
            "volume_24h": [500.0, 1000.0, 750.0],
            "liquidity_score": [2.0, 2.0, 2.0],
        }
    )
    engine = SignalEngine(SignalEngineConfig(liquidity_threshold=0.0))
    signals = engine.generate_all_symbol_signals(
        df,
        active_exchange_ids=["binance", "bybit", "okx"],
    )
    assert len(signals) == 1
    assert signals[0].symbol == "BTC/USDT"
    # binance (0.0001) long vs bybit (0.0009) short — largest spread among pairs
    assert {signals[0].leg_long_exchange, signals[0].leg_short_exchange} == {
        "binance",
        "bybit",
    }
