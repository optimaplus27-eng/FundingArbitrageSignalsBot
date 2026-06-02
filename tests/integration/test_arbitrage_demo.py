"""
Тест arбитражной ситуации с мок-данными.
"""

import pytest
import pandas as pd
from src.data.pipeline import validate_raw_data, normalize_and_group, calculate_metrics
from src.core.signal_engine import SignalEngine, SignalEngineConfig


@pytest.mark.asyncio
async def test_arbitrage_scenario():
    """Создать мок-данные и проверить что генерируются арбитраж сигналы."""
    
    # Сценарий: BTC имеет разные funding rates на разных биржах
    mock_data = [
        # BTC на binance - высокий funding rate
        {
            "exchange_id": "binance",
            "symbol": "BTC/USDT",
            "funding_rate": 0.0002,  # 0.02%
            "mark_price": 67_500.0,
            "open_interest": 5_000_000_000,
            "volume_24h": 25_000_000_000,
        },
        # BTC на bybit - низкий funding rate
        {
            "exchange_id": "bybit",
            "symbol": "BTC/USDT",
            "funding_rate": 0.00005,  # 0.005%
            "mark_price": 67_490.0,
            "open_interest": 3_000_000_000,
            "volume_24h": 15_000_000_000,
        },
        # BTC на okx
        {
            "exchange_id": "okx",
            "symbol": "BTC/USDT",
            "funding_rate": 0.00012,  # 0.012%
            "mark_price": 67_480.0,
            "open_interest": 2_500_000_000,
            "volume_24h": 12_000_000_000,
        },
        # ETH на binance
        {
            "exchange_id": "binance",
            "symbol": "ETH/USDT",
            "funding_rate": 0.00015,
            "mark_price": 3_500.0,
            "open_interest": 2_000_000_000,
            "volume_24h": 10_000_000_000,
        },
        # ETH на bybit
        {
            "exchange_id": "bybit",
            "symbol": "ETH/USDT",
            "funding_rate": 0.00008,
            "mark_price": 3_495.0,
            "open_interest": 1_500_000_000,
            "volume_24h": 8_000_000_000,
        },
    ]

    print("\n" + "="*80)
    print("[DEMO] ARBITRAGE TEST SCENARIO")
    print("="*80)
    
    print("\n[DATA] Raw data:")
    df = pd.DataFrame(mock_data)
    for _, row in df.iterrows():
        print(f"  {row['exchange_id']:10} {row['symbol']:10} FR={row['funding_rate']:8.6f}")

    # Validation
    print("\n[OK] Validation...")
    df_valid = validate_raw_data(df)
    print(f"  [OK] {len(df_valid)} valid rows")

    # Normalization
    print("\n[OK] Normalization...")
    grouped = normalize_and_group(df_valid)
    print(f"  [OK] Grouped: {list(grouped.keys())}")

    # Metrics
    print("\n[OK] Metrics...")
    df_metrics = calculate_metrics(grouped)
    print(f"  [OK] {len(df_metrics)} rows")

    # Signals
    print("\n[OK] Signal generation...")
    config = SignalEngineConfig(
        trade_amount_per_leg=10000.0,
        liquidity_threshold=0.1,
        top_n=10,
    )
    engine = SignalEngine(config=config)
    signals = engine.generate_signals(df_metrics)
    
    print(f"\n[RESULT] Signals found: {len(signals)}")
    if signals:
        for i, sig in enumerate(signals, 1):
            print(f"\n  Signal #{i}: {sig.symbol}")
            print(f"    Long:  {sig.leg_long_exchange:10} FR={sig.funding_rate_long:8.6f}")
            print(f"    Short: {sig.leg_short_exchange:10} FR={sig.funding_rate_short:8.6f}")
            print(f"    Spread: {sig.spread_fund*100:5.3f}%")
            print(f"    Profit: ${sig.net_profit:10.2f} (ROI={sig.pnl_pct*100:5.2f}%)")
    
    print("\n" + "="*80)
    assert len(signals) > 0, "Must find arbitrage signals"
