"""
Quick MVP test runner - запускает один цикл с мок-данными без интернета.
"""

import asyncio
import pandas as pd
from datetime import datetime, timedelta, timezone
from src.data.pipeline import validate_raw_data, normalize_and_group, calculate_metrics
from src.core.signal_engine import SignalEngine, SignalEngineConfig


def format_funding_interval(minutes: int) -> str:
    """Format funding interval in human-readable format."""
    if minutes >= 60:
        hours = minutes / 60
        if hours == int(hours):
            return f"{int(hours)}h"
        return f"{hours:.1f}h"
    return f"{minutes}m"


def format_next_funding(dt: datetime | None) -> str:
    """Format next funding time."""
    if dt is None:
        return "---"
    now = datetime.now(timezone.utc)
    delta = dt - now
    total_seconds = int(delta.total_seconds())
    
    if total_seconds <= 0:
        return "Now"
    elif total_seconds < 60:
        return f"{total_seconds}s"
    elif total_seconds < 3600:
        minutes = total_seconds // 60
        return f"{minutes}m"
    else:
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        if minutes > 0:
            return f"{hours}h {minutes}m"
        return f"{hours}h"


async def run_mvp_demo():
    """Запустить демонстрацию MVP с мок-данными."""
    
    print("="*80)
    print("FUNDING ARBITRAGE SIGNALS BOT - MVP DEMO")
    print("="*80)
    
    now = datetime.now(timezone.utc)
    next_funding = now + timedelta(hours=8)
    
    # Мок-данные: разные funding rates на разных биржах
    mock_data = [
        # BTC - высокий разброс ставок
        {
            "exchange_id": "binance",
            "symbol": "BTC/USDT",
            "funding_rate": 0.0002,  # 0.02%
            "mark_price": 67_500.0,
            "open_interest": 5_000_000_000,
            "volume_24h": 25_000_000_000,
            "funding_interval_minutes": 480,
            "next_funding_time": next_funding,
        },
        {
            "exchange_id": "bybit",
            "symbol": "BTC/USDT",
            "funding_rate": 0.00005,  # 0.005%
            "mark_price": 67_490.0,
            "open_interest": 3_000_000_000,
            "volume_24h": 15_000_000_000,
            "funding_interval_minutes": 480,
            "next_funding_time": next_funding,
        },
        {
            "exchange_id": "okx",
            "symbol": "BTC/USDT",
            "funding_rate": 0.00012,  # 0.012%
            "mark_price": 67_480.0,
            "open_interest": 2_500_000_000,
            "volume_24h": 12_000_000_000,
            "funding_interval_minutes": 480,
            "next_funding_time": next_funding,
        },
        # ETH
        {
            "exchange_id": "binance",
            "symbol": "ETH/USDT",
            "funding_rate": 0.00015,
            "mark_price": 3_500.0,
            "open_interest": 2_000_000_000,
            "volume_24h": 10_000_000_000,
            "funding_interval_minutes": 480,
            "next_funding_time": next_funding,
        },
        {
            "exchange_id": "bybit",
            "symbol": "ETH/USDT",
            "funding_rate": 0.00008,
            "mark_price": 3_495.0,
            "open_interest": 1_500_000_000,
            "volume_24h": 8_000_000_000,
            "funding_interval_minutes": 480,
            "next_funding_time": next_funding,
        },
        # SOL
        {
            "exchange_id": "binance",
            "symbol": "SOL/USDT",
            "funding_rate": 0.0001,
            "mark_price": 145.0,
            "open_interest": 1_000_000_000,
            "volume_24h": 5_000_000_000,
            "funding_interval_minutes": 480,
            "next_funding_time": next_funding,
        },
        {
            "exchange_id": "okx",
            "symbol": "SOL/USDT",
            "funding_rate": 0.00003,
            "mark_price": 144.8,
            "open_interest": 800_000_000,
            "volume_24h": 3_000_000_000,
            "funding_interval_minutes": 480,
            "next_funding_time": next_funding,
        },
    ]

    print("\n[1/4] Raw funding rates from exchanges:")
    df = pd.DataFrame(mock_data)
    for _, row in df.iterrows():
        fr_pct = row['funding_rate'] * 100
        interval = format_funding_interval(row['funding_interval_minutes'])
        print(f"  {row['exchange_id']:10} {row['symbol']:10} FR={row['funding_rate']:8.6f} ({fr_pct:.4f}%) [{interval}]")

    # Pipeline
    print("\n[2/4] Running pipeline (validation -> normalization -> metrics)...")
    df_valid = validate_raw_data(df)
    grouped = normalize_and_group(df_valid)
    df_metrics = calculate_metrics(grouped)
    print(f"  Processed {len(df_metrics)} rows")

    # Signal generation
    print("\n[3/4] Generating arbitrage signals...")
    config = SignalEngineConfig(
        trade_amount_per_leg=10000.0,
        liquidity_threshold=0.1,
        top_n=10,
    )
    engine = SignalEngine(config=config)
    signals = engine.generate_signals(df_metrics)
    
    # Results
    print(f"\n[4/4] RESULTS: Found {len(signals)} arbitrage opportunities")
    print("="*80)
    
    if signals:
        for i, sig in enumerate(signals, 1):
            interval = format_funding_interval(sig.funding_interval_minutes)
            next_fund = format_next_funding(sig.next_funding_long_time)
            print(f"\n>>> SIGNAL #{i}: {sig.symbol}")
            print(f"    Long  on {sig.leg_long_exchange:10} @ FR={sig.funding_rate_long:.6f} ({sig.funding_rate_long*100:.4f}%)")
            print(f"    Short on {sig.leg_short_exchange:10} @ FR={sig.funding_rate_short:.6f} ({sig.funding_rate_short*100:.4f}%)")
            print(f"    Spread:     {sig.spread_fund*100:.4f}% per cycle")
            print(f"    Net Profit: ${sig.net_profit:.2f} per ${sig.capital:,.0f} capital")
            print(f"    ROI:        {sig.pnl_pct*100:.2f}%")
            print(f"    Funding:    Every {interval}, Next: {next_fund}")
            print(f"    Liquidity:  {sig.liquidity_score:.2f}")
    else:
        print("\nNo profitable arbitrage opportunities found in this cycle.")
    
    print("\n" + "="*80)
    print("MVP DEMO COMPLETE")
    print("="*80)
    
    return signals


if __name__ == "__main__":
    signals = asyncio.run(run_mvp_demo())
