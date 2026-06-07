#!/usr/bin/env python3
"""Test with custom User-Agent header."""

import asyncio
import sys
import ccxt.async_support as ccxt

async def test_with_mozilla_header():
    """Test with Mozilla User-Agent to bypass firewall."""
    print("Testing Binance (Mozilla User-Agent)...")
    
    exchange = ccxt.binance({
        'enableRateLimit': True,
        'options': {'defaultType': 'future'},
        'headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        },
    })
    
    try:
        await exchange.load_markets()
        print(f"  [OK] load_markets successful")
        
        symbol = 'BTC/USDT'
        result = await exchange.fetch_funding_rate(symbol)
        print(f"  [OK] Funding rate: {result['fundingRate']}")
        print(f"  [OK] Mark price: {result['markPrice']}")
        
        await exchange.close()
        return True
        
    except Exception as e:
        print(f"  [ERROR] {type(e).__name__}: {e}")
        await exchange.close()
        return False


async def main():
    print("=" * 60)
    print("Custom User-Agent Test")
    print("=" * 60)
    print()
    
    result = await test_with_mozilla_header()
    
    print()
    if result:
        print("SUCCESS!")
        print("Solution: Update fetchers.py to use Mozilla User-Agent")
    else:
        print("FAILED! Still blocked even with Mozilla header.")
    
    print("=" * 60)
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
