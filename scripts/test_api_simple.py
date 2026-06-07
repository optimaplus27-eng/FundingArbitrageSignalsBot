#!/usr/bin/env python3
"""Simple API test with detailed logging."""

import asyncio
import sys
import ccxt.async_support as ccxt

async def test_binance_simple():
    """Simple test without API keys first."""
    print("Testing Binance (public API)...")
    
    exchange = ccxt.binance({
        'enableRateLimit': True,
        'options': {'defaultType': 'future'},
    })
    
    try:
        await exchange.load_markets()
        print(f"  [OK] load_markets successful")
        
        # Try public futures endpoint
        symbol = 'BTC/USDT'
        market = exchange.market(symbol)
        print(f"  Market info: {market['id']}")
        
        # Fetch funding rate
        result = await exchange.fetch_funding_rate(symbol)
        print(f"  [OK] Funding rate: {result['fundingRate']}")
        print(f"  Mark price: {result['markPrice']}")
        
        await exchange.close()
        return True
        
    except Exception as e:
        print(f"  [ERROR] {type(e).__name__}: {e}")
        await exchange.close()
        return False


async def test_binance_private():
    """Test with API keys."""
    print("\nTesting Binance (private API)...")
    
    exchange = ccxt.binance({
        'enableRateLimit': True,
        'options': {'defaultType': 'future'},
        'apiKey': 'W2DqwLxy3YQ8fKF2XZNOBeD7iWVbvo2wn6y3B7twpfOAL789cGvbMLWXMfzyZl8Y',
        'secret': 'V4VBsJhv9D8ZW06pKKdVZRyx8hzEKsUeWwBaPSNY2J08Ph0tVZAjQuB3VOhYSckO',
    })
    
    try:
        await exchange.load_markets()
        print(f"  [OK] load_markets successful with API keys")
        
        # Try authenticated endpoint
        balance = await exchange.fetch_balance()
        print(f"  [OK] Balance fetched")
        
        await exchange.close()
        return True
        
    except Exception as e:
        print(f"  [ERROR] {type(e).__name__}: {e}")
        await exchange.close()
        return False


async def main():
    print("=" * 60)
    print("Simple API Test")
    print("=" * 60)
    print()
    
    result1 = await test_binance_simple()
    result2 = await test_binance_private()
    
    print()
    print("=" * 60)
    print("Summary:")
    print(f"  Public API:  {'[OK]' if result1 else '[FAILED]'}")
    print(f"  Private API: {'[OK]' if result2 else '[FAILED]'}")
    print("=" * 60)
    
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
