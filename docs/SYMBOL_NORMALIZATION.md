# Symbol Normalization Rules

## Overview

Different exchanges use different ticker formats for the same trading pairs. This document defines the normalization rules used to map internal symbol format (`BASE/USDT`) to exchange-specific formats.

## Internal Format

All symbols in the bot use the format: `BASE/USDT`
- Examples: `BTC/USDT`, `ETH/USDT`, `SHIB/USDT`, `PEPE/USDT`

## Exchange-Specific Formats

### Binance

- **Format**: `BASEUSDT` (no slash, uppercase)
- **Example**: `BTC/USDT` → `BTCUSDT`
- **Implementation**: `symbol.replace("/", "")`

### Bybit

- **Format**: `BASEUSDT` (no slash, uppercase)
- **Example**: `BTC/USDT` → `BTCUSDT`
- **Special Cases**:
  - `MATIC/USDT` → `POLYGONUSDT` (MATIC renamed to POLYGON)
  - `1000PEPE/USDT` → `1000PEPEUSDT` (leverage token format)
  - `1000SHIB/USDT` → `1000SHIBUSDT` (leverage token format)

### OKX

- **Format**: `BASE-USD-SWAP` (perpetual swap)
- **Example**: `BTC/USDT` → `BTC-USD-SWAP`
- **Whitelist**: Only ~40 major coins supported (see `src/data/requests_fetcher.py`)

## Symbol Alias Mapping (Bybit)

### Renamed Coins
| Internal | Bybit Format | Notes |
|----------|--------------|-------|
| MATIC/USDT | POLYGONUSDT | Polygon renamed |

### Leverage Token Format (Universal Pattern)

**Pattern**: `1000[A-Z]+` (1000 + any uppercase letters)

Bybit uses prefix `1000` for leveraged tokens. This is an **open-ended pattern** - any coin can have this format:

| Internal | Bybit Format | Notes |
|----------|--------------|-------|
| 1000SHIB/USDT | 1000SHIBUSDT | Any coin |
| 1000PEPE/USDT | 1000PEPEUSDT | Any coin |
| 1000SATS/USDT | 1000SATSUSDT | Any coin |
| 1000DOGE/USDT | 1000DOGEUSDT | Any coin |
| 1000XXX/USDT | 1000XXXUSDT | Any coin |

**Implementation**:
```python
import re

# Universal regex pattern for leverage tokens
if re.match(r"^1000[A-Z]+$", bybit_base):
    # Already in leverage token format, use as-is
    bybit_symbol = bybit_base
else:
    # Regular symbol (apply aliases if needed)
    bybit_symbol = bybit_aliases.get(bybit_base, bybit_base)
```

This automatically handles **any** coin in 1000XXX format without manual configuration.

## Implementation

Normalization is handled in `src/data/requests_fetcher.py`:

```python
# Bybit alias mapping
bybit_aliases = {
    "POLYGON": "POLYGON",
    "1000PEPE": "1000PEPE",
    "1000SHIB": "1000SHIB",
    "1000SATS": "1000SATS",
}

bybit_symbol = bybit_aliases.get(base, base)
```

## Adding New Symbols

1. Add to `config/exchanges.yaml` in internal format: `NEWCOIN/USDT`
2. If exchange uses different ticker, add alias in `src/data/requests_fetcher.py`
3. Verify symbol exists on exchange via API
4. Run `python scripts/add_coinglass_symbols.py` to auto-discover supported symbols

## Troubleshooting

**Issue**: "Bybit no data for SYMBOL"
- **Cause**: Symbol not supported on Bybit or wrong format
- **Solution**: Check exchange API directly, add alias if needed

**Issue**: "OKX does not support SYMBOL (not in whitelist)"
- **Cause**: Symbol not in OKX whitelist
- **Solution**: Add to whitelist in `src/data/requests_fetcher.py` or remove from config

## Supported Symbols

See `scripts/add_coinglass_symbols.py` for automatic symbol discovery across exchanges.
