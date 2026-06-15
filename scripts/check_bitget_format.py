"""Check BitGet symbol format."""
import asyncio
import ccxt.async_support as ccxt


async def main():
    ex = ccxt.bitget({'options': {'defaultType': 'future'}})
    await ex.load_markets()
    
    # Get USDT futures symbols
    usdt_symbols = [s for s in list(ex.markets.keys()) if 'USDT' in s and s.endswith('USDT')]
    
    print(f"BitGet total markets: {len(ex.markets)}")
    print(f"USDT futures symbols (first 20): {usdt_symbols[:20]}")
    
    # Determine format
    if usdt_symbols:
        sample = usdt_symbols[0]
        if sample.endswith('/USDT'):
            print("\nFormat: /USDT (e.g., BTC/USDT)")
        elif sample.endswith('-USDT'):
            print("\nFormat: -USDT (e.g., BTC-USDT)")
        elif sample.endswith('USDT'):
            print("\nFormat: USDT (e.g., BTCUSDT)")
        else:
            print(f"\nUnknown format: {sample}")
    
    await ex.close()


if __name__ == "__main__":
    asyncio.run(main())
