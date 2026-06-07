#!/usr/bin/env python3
"""Test new requests fetcher."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.data.models import ExchangeConfig
from src.data.requests_fetcher import RequestsFetcher


def test_binance():
    """Test Binance fetch."""
    print("Testing Binance...")
    
    config = ExchangeConfig(
        id="binance",
        name="Binance",
        enabled=True,
        priority=["rest"],
        default_commission=0.0004,
    )
    
    fetcher = RequestsFetcher(config)
    
    try:
        results = fetcher.fetch("binance", ["BTC/USDT", "ETH/USDT"])
        print(f"  [OK] Fetched {len(results)} rows")
        
        for row in results:
            print(f"    {row.symbol}: rate={row.funding_rate:.6f}, mark=${row.mark_price:,.2f}")
        
        return True
        
    except Exception as e:
        print(f"  [FAILED] {e}")
        return False


def test_bybit():
    """Test Bybit fetch."""
    print("\nTesting Bybit...")
    
    config = ExchangeConfig(
        id="bybit",
        name="Bybit",
        enabled=True,
        priority=["rest"],
        default_commission=0.0006,
    )
    
    fetcher = RequestsFetcher(config)
    
    try:
        results = fetcher.fetch("bybit", ["BTC/USDT", "ETH/USDT"])
        print(f"  [OK] Fetched {len(results)} rows")
        
        for row in results:
            print(f"    {row.symbol}: rate={row.funding_rate:.6f}, mark=${row.mark_price:,.2f}")
        
        return True
        
    except Exception as e:
        print(f"  [FAILED] {e}")
        return False


def test_okx():
    """Test OKX fetch."""
    print("\nTesting OKX...")
    
    config = ExchangeConfig(
        id="okx",
        name="OKX",
        enabled=True,
        priority=["rest"],
        default_commission=0.0005,
    )
    
    fetcher = RequestsFetcher(config)
    
    try:
        results = fetcher.fetch("okx", ["BTC/USDT", "ETH/USDT"])
        print(f"  [OK] Fetched {len(results)} rows")
        
        for row in results:
            print(f"    {row.symbol}: rate={row.funding_rate:.6f}, mark=${row.mark_price:,.2f}")
        
        return True
        
    except Exception as e:
        print(f"  [FAILED] {e}")
        return False


def main():
    print("=" * 60)
    print("Requests Fetcher Test")
    print("=" * 60)
    print()
    
    results = {
        "Binance": test_binance(),
        "Bybit": test_bybit(),
        "OKX": test_okx(),
    }
    
    print()
    print("=" * 60)
    print("Summary:")
    for ex, ok in results.items():
        print(f"  {ex:10s}: {'[OK]' if ok else '[FAILED]'}")
    print("=" * 60)
    
    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
