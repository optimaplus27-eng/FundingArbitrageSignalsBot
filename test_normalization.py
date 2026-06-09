"""Test symbol normalization for all exchanges."""
import sys
sys.path.insert(0, 'src')

from data.requests_fetcher import RequestsFetcher

# Test normalize_symbol for all exchanges
test_symbols = ['BTC', '1000SHIB', '1000PEPE', 'MATIC', '1000ANYCOIN']

print("Symbol Normalization Test")
print("=" * 60)

for symbol in test_symbols:
    print(f"\n{symbol}:")
    print(f"  Binance: {RequestsFetcher.normalize_symbol(symbol, 'binance')}")
    print(f"  Bybit:   {RequestsFetcher.normalize_symbol(symbol, 'bybit')}")
    print(f"  OKX:     {RequestsFetcher.normalize_symbol(symbol, 'okx')}")
