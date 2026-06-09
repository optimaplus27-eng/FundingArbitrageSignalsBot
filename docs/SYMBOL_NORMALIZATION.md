# Symbol Normalization Rules

## Overview

Different exchanges use different ticker formats for the same trading pairs. This document defines the normalization rules used to map internal symbol format (`BASE/USDT`) to exchange-specific formats.

## Internal Format

All symbols in the bot use the format: `BASE/USDT`
- Examples: `BTC/USDT`, `ETH/USDT`, `1000SHIB/USDT`, `1000PEPE/USDT`

## Exchange-Specific Formats

| Exchange | Format | Example |
|----------|--------|---------|
| Binance | `BASEUSDT` | `BTCUSDT` |
| Bybit | `BASEUSDT` | `BTCUSDT` |
| OKX | `BASE-USD-SWAP` | `BTC-USD-SWAP` |

## Universal Leverage Token Pattern (ALL EXCHANGES)

**Pattern**: `1000[A-Z]+` (1000 + any uppercase letters)

This is an **open-ended pattern** that applies to **ALL exchanges** automatically:

| Internal Format | Binance | Bybit | OKX |
|-----------------|---------|-------|-----|
| `1000SHIB/USDT` | `1000SHIB` | `1000SHIB` | `1000SHIB-USD-SWAP` |
| `1000PEPE/USDT` | `1000PEPE` | `1000PEPE` | `1000PEPE-USD-SWAP` |
| `1000SATS/USDT` | `1000SATS` | `1000SATS` | `1000SATS-USD-SWAP` |
| `1000XXX/USDT` | `1000XXX` | `1000XXX` | `1000XXX-USD-SWAP` |

**Implementation**:
```python
# Universal regex pattern (applies to all exchanges)
if re.match(r"^1000[A-Z]+$", base_symbol):
    # Already in correct format for all exchanges
    return base_symbol
```

This automatically handles **any** coin in 1000XXX format without manual configuration.

## Exchange-Specific Aliases

### Bybit Only

| Internal | Bybit Format | Notes |
|----------|--------------|-------|
| MATIC/USDT | POLYGONUSDT | Polygon renamed |

### Binance & OKX

No special aliases - symbols used as-is.

## Implementation

Normalization is handled in `src/data/requests_fetcher.py`:

```python
class RequestsFetcher:
    # Universal pattern for leverage tokens
    LEVERAGE_TOKEN_PATTERN = re.compile(r"^1000[A-Z]+$")
    
    # Exchange-specific aliases (only Bybit)
    SYMBOL_ALIASES = {
        "MATIC": "POLYGON",
    }
    
    @staticmethod
    def normalize_symbol(base_symbol: str, exchange_id: str) -> str:
        # Check for 1000XXX pattern (universal)
        if LEVERAGE_TOKEN_PATTERN.match(base_symbol):
            return base_symbol
        
        # Apply exchange-specific aliases
        if exchange_id == "bybit":
            return SYMBOL_ALIASES.get(base_symbol, base_symbol)
        
        return base_symbol
```

## Adding New Symbols

1. Add to `config/exchanges.yaml` in internal format: `NEWCOIN/USDT` or `1000NEWCOIN/USDT`
2. If exchange uses different ticker (only Bybit), add alias in `src/data/requests_fetcher.py`
3. Verify symbol exists on exchange via API
4. Run `python scripts/add_coinglass_symbols.py` to auto-discover supported symbols

## Troubleshooting

**Issue**: "Exchange API error for SYMBOL"
- **Cause**: Symbol not supported on exchange or wrong format
- **Solution**: Check exchange API directly

**Issue**: "No data for SYMBOL"
- **Cause**: Symbol not supported on exchange
- **Solution**: Symbol may not be available on that exchange

## Supported Symbols

See `scripts/add_coinglass_symbols.py` for automatic symbol discovery across exchanges.
