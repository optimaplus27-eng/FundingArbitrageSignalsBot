#!/usr/bin/env python3
"""Test API fetch with real credentials."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.data.fetchers import APIRESTFetcher
from src.data.models import ExchangeConfig


async def test_binance_fetch():
    """Test fetching funding data from Binance with API credentials."""
    
    config = ExchangeConfig(
        id="binance",
        name="Binance",
        enabled=True,
        priority=["rest", "websocket", "web"],
        default_commission=0.0004,
        commission=None,
        api_key="W2DqwLxy3YQ8fKF2XZNOBeD7iWVbvo2wn6y3B7twpfOAL789cGvbMLWXMfzyZl8Y",
        api_secret="V4VBsJhv9D8ZW06pKKdVZRyx8hzEKsUeWwBaPSNY2J08Ph0tVZAjQuB3VOhYSckO",
        api_passphrase=None,
        market_type="futures",
        symbol_format="/USDT",
        ws_dynamic=True,
        ws_concurrency=10,
        ws_max_concurrency=20,
        ws_timeout=5.0,
        ws_retries=2,
        ws_backoff_base=0.5,
        ws_scale_up_threshold=0.05,
        ws_scale_down_idle=5.0,
    )
    
    fetcher = APIRESTFetcher(config)
    
    symbols = ["BTC/USDT", "ETH/USDT"]
    
    print(f"Testing Binance API fetch...")
    print(f"Symbols: {symbols}")
    print()
    
    try:
        results = await fetcher.fetch("binance", symbols)
        
        print(f"[SUCCESS] Fetched {len(results)} rows")
        print()
        
        for row in results:
            print(f"  {row.symbol}:")
            print(f"    Funding Rate: {row.funding_rate:.6f} ({row.funding_rate * 100:.4f}%)")
            print(f"    Mark Price: ${row.mark_price:,.2f}")
            if row.next_funding_time:
                from datetime import datetime, timezone
                now = datetime.now(timezone.utc)
                delta = row.next_funding_time - now
                hours = delta.total_seconds() / 3600
                print(f"    Next Funding: In {hours:.1f}h")
            print()
        
        return True
        
    except Exception as e:
        print(f"[FAILED] {e}")
        return False


async def test_bybit_fetch():
    """Test fetching funding data from Bybit with API credentials."""
    
    config = ExchangeConfig(
        id="bybit",
        name="Bybit",
        enabled=True,
        priority=["rest", "websocket", "web"],
        default_commission=0.0006,
        commission=None,
        api_key="pCARKBUkGGdf59uWJR",
        api_secret="ZeAFeZ8kLvBo5G89botyP87FxXAnFpuj9VZT",
        api_passphrase=None,
        market_type="futures",
        symbol_format="USDT",
        ws_dynamic=True,
        ws_concurrency=10,
        ws_max_concurrency=20,
        ws_timeout=5.0,
        ws_retries=2,
        ws_backoff_base=0.5,
        ws_scale_up_threshold=0.05,
        ws_scale_down_idle=5.0,
    )
    
    fetcher = APIRESTFetcher(config)
    
    symbols = ["BTC/USDT", "ETH/USDT"]
    
    print(f"Testing Bybit API fetch...")
    print(f"Symbols: {symbols}")
    print()
    
    try:
        results = await fetcher.fetch("bybit", symbols)
        
        print(f"[SUCCESS] Fetched {len(results)} rows")
        print()
        
        for row in results:
            print(f"  {row.symbol}:")
            print(f"    Funding Rate: {row.funding_rate:.6f} ({row.funding_rate * 100:.4f}%)")
            print(f"    Mark Price: ${row.mark_price:,.2f}")
            if row.next_funding_time:
                from datetime import datetime, timezone
                now = datetime.now(timezone.utc)
                delta = row.next_funding_time - now
                hours = delta.total_seconds() / 3600
                print(f"    Next Funding: In {hours:.1f}h")
            print()
        
        return True
        
    except Exception as e:
        print(f"[FAILED] {e}")
        return False


async def test_okx_fetch():
    """Test fetching funding data from OKX with API credentials."""
    
    config = ExchangeConfig(
        id="okx",
        name="OKX",
        enabled=True,
        priority=["rest", "websocket", "web"],
        default_commission=0.0005,
        commission=None,
        api_key="666a9bf7-fc52-4400-b425-59cb29316b78",
        api_secret="5AF4B16322B51946C11E9E0E7DB73ECC",
        api_passphrase="Gulnaz0304!",
        market_type="futures",
        symbol_format="-USDT",
        ws_dynamic=True,
        ws_concurrency=10,
        ws_max_concurrency=20,
        ws_timeout=5.0,
        ws_retries=2,
        ws_backoff_base=0.5,
        ws_scale_up_threshold=0.05,
        ws_scale_down_idle=5.0,
    )
    
    fetcher = APIRESTFetcher(config)
    
    symbols = ["BTC/USDT", "ETH/USDT"]
    
    print(f"Testing OKX API fetch...")
    print(f"Symbols: {symbols}")
    print()
    
    try:
        results = await fetcher.fetch("okx", symbols)
        
        print(f"[SUCCESS] Fetched {len(results)} rows")
        print()
        
        for row in results:
            print(f"  {row.symbol}:")
            print(f"    Funding Rate: {row.funding_rate:.6f} ({row.funding_rate * 100:.4f}%)")
            print(f"    Mark Price: ${row.mark_price:,.2f}")
            if row.next_funding_time:
                from datetime import datetime, timezone
                now = datetime.now(timezone.utc)
                delta = row.next_funding_time - now
                hours = delta.total_seconds() / 3600
                print(f"    Next Funding: In {hours:.1f}h")
            print()
        
        return True
        
    except Exception as e:
        print(f"[FAILED] {e}")
        return False


async def test_bitget_fetch():
    """Test fetching funding data from BitGet (loads config from exchanges.yaml)."""
    from src.utils.config_manager import ConfigManager

    cfg = ConfigManager().load()
    bitget_cfg = next((ex for ex in cfg.exchanges if ex.id == "bitget"), None)
    if bitget_cfg is None:
        print("Bitget not configured — skipping")
        return True

    fetcher = APIRESTFetcher(bitget_cfg)
    symbols = ["BTC/USDT", "ETH/USDT"]

    print("Testing BitGet API fetch...")
    print(f"Symbols: {symbols}")
    print()

    try:
        results = await fetcher.fetch("bitget", symbols)

        print(f"[SUCCESS] Fetched {len(results)} rows")
        print()

        for row in results:
            print(f"  {row.symbol}:")
            print(f"    Funding Rate: {row.funding_rate:.6f} ({row.funding_rate * 100:.4f}%)")
            print(f"    Mark Price: ${row.mark_price:,.2f}")
            if row.next_funding_time:
                from datetime import datetime, timezone

                now = datetime.now(timezone.utc)
                delta = row.next_funding_time - now
                hours = delta.total_seconds() / 3600
                print(f"    Next Funding: In {hours:.1f}h")
            print()

        return len(results) > 0

    except Exception as e:
        print(f"[FAILED] {e}")
        return False


async def main():
    print("=" * 60)
    print("API FETCH TEST - Real Credentials")
    print("=" * 60)
    print()
    
    results = {}
    
    results["Binance"] = await test_binance_fetch()
    print("-" * 60)
    print()
    
    results["Bybit"] = await test_bybit_fetch()
    print("-" * 60)
    print()
    
    results["OKX"] = await test_okx_fetch()
    print("-" * 60)
    print()

    results["BitGet"] = await test_bitget_fetch()
    print("-" * 60)
    print()

    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    
    for exchange, success in results.items():
        status = "[OK]" if success else "[FAILED]"
        print(f"  {exchange:10s}: {status}")
    
    all_ok = all(results.values())
    print()
    if all_ok:
        print("All exchanges working!")
    else:
        print("Some exchanges failed - check API permissions")
    
    return 0 if all_ok else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
