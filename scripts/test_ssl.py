#!/usr/bin/env python3
"""Test with SSL verification disabled."""

import asyncio
import sys
import ssl
import ccxt.async_support as ccxt

async def test_no_ssl_verify():
    """Test with SSL verification disabled."""
    print("Testing Binance (SSL verify disabled)...")
    
    # Create SSL context that doesn't verify certificates
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    
    exchange = ccxt.binance({
        'enableRateLimit': True,
        'options': {'defaultType': 'future'},
        'ssl': ssl_context,
        'aiohttp_trust_env': False,
    })
    
    try:
        await exchange.load_markets()
        print(f"  [OK] load_markets successful")
        
        symbol = 'BTC/USDT'
        result = await exchange.fetch_funding_rate(symbol)
        print(f"  [OK] Funding rate: {result['fundingRate']}")
        
        await exchange.close()
        return True
        
    except Exception as e:
        print(f"  [ERROR] {type(e).__name__}: {e}")
        await exchange.close()
        return False


async def main():
    print("=" * 60)
    print("SSL Verification Disabled Test")
    print("=" * 60)
    print()
    
    result = await test_no_ssl_verify()
    
    print()
    if result:
        print("SUCCESS! Problem is SSL certificate verification.")
        print("Solution: Add API domains to antivirus SSL inspection exceptions.")
    else:
        print("FAILED! Problem is not SSL certificates.")
        print("Solution: Check firewall/proxy/network settings.")
    
    print("=" * 60)
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
