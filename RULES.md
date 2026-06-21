# Project Rules - Funding Arbitrage Signals Bot

## Architecture

### Core Components

1. **Data Fetching** (`src/data/`)
   - `requests_fetcher.py`: REST API fetchers for each exchange
   - `ws_fetcher.py`: WebSocket fetchers for real-time data
   - `fallback_adapter.py`: Multi-source adapter with fallback logic

2. **Signal Generation** (`src/signals/`)
   - Arbitrage opportunity detection
   - PNL calculation
   - Signal ranking and filtering

3. **Configuration** (`config/`)
   - `exchanges.yaml`: Exchange settings, API keys, symbols
   - `alerts.yaml`: Notification settings

4. **UI** (`src/ui/`)
   - NiceGUI-based dashboard
   - Real-time monitoring
   - Configuration management

## Symbol Normalization

### Internal Format
- All symbols use: `BASE/USDT` (e.g., `BTC/USDT`, `ETH/USDT`, `1000SHIB/USDT`)

### Exchange Formats
| Exchange | Format | Example |
|----------|--------|---------|
| Binance | `BASEUSDT` | `BTCUSDT` |
| Bybit | `BASEUSDT` | `BTCUSDT` |
| OKX | `BASE-USD-SWAP` | `BTC-USD-SWAP` |
| BitGet | `BASEUSDT` | `BTCUSDT` |

### Universal Leverage Token Pattern (All Exchanges)

**Pattern**: `1000[A-Z]+` (1000 + any uppercase letters)

Applies to **ALL exchanges** automatically:

| Internal | Binance | Bybit | OKX | BitGet |
|----------|---------|-------|-----|--------|
| `1000SHIB/USDT` | `1000SHIB` | `1000SHIB` | `1000SHIB-USD-SWAP` | `1000SHIB` |
| `1000PEPE/USDT` | `1000PEPE` | `1000PEPE` | `1000PEPE-USD-SWAP` | `1000PEPE` |
| `1000XXX/USDT` | `1000XXX` | `1000XXX` | `1000XXX-USD-SWAP` | `1000XXX` |

**Implementation**: Regex `^1000[A-Z]+$` automatically detects and handles any leverage token format.

### Exchange-Specific Aliases

Only **Bybit** has special alias mapping:
- `MATIC/USDT` → `POLYGONUSDT` (Polygon renamed)

### OKX Whitelist
OKX only supports ~40 major coins. Whitelist in `src/data/requests_fetcher.py`:
- Major: BTC, ETH, SOL, XRP, DOGE, ADA, AVAX, DOT, LINK
- Large cap: UNI, ATOM, LTC, BCH, ALGO, FIL, AAVE, ETC, NEAR, APT
- Mid cap: ARB, OP, INJ, SEI, SUI, TIA, RUNE, XTZ, SNX, FLR, QNT, LDO, GRT, STX, IMX

## Adding New Symbols

1. **Manual**: Add to `config/exchanges.yaml` as `NEWCOIN/USDT`
2. **Auto-discovery**: Run `python scripts/add_coinglass_symbols.py`
   - Fetches top 10 symbols by PNL
   - Filters by common support across enabled exchanges
   - Updates config automatically

## Configuration

### Required Fields (per exchange)
```yaml
- id: exchange_id
  name: Exchange Name
  enabled: true/false
  priority: [rest, websocket, web]
  api_key: "your_key"
  api_secret: "your_secret"
  market_type: futures
```

### Symbol List
```yaml
symbols:
  - BTC/USDT
  - ETH/USDT
  - ...
```

**Max symbols**: 50 (enforced by auto-discovery script)

## API Keys & Security

- Store in `config/exchanges.yaml`
- **DO NOT** commit to git (`.gitignore` includes `config/*.yaml`)
- Use environment variables for production

### API Key Requirements by Exchange

| Exchange | Required Fields | Notes |
|----------|-----------------|-------|
| Binance | `api_key`, `api_secret` | Public/Private mode |
| Bybit | `api_key`, `api_secret` | Public/Private mode |
| OKX | `api_key`, `api_secret`, `api_passphrase` | **Passphrase required** |
| BitGet | `api_key`, `api_secret`, `api_passphrase` | **Passphrase required** |
| Others | `api_key`, `api_secret` | Public/Private mode |

**Important**: All API keys must have **"Read"** permission enabled.

## Testing

### Run Once
```bash
python main.py --run-once
```
Generates 10 signals, exports to CSV, sends Telegram notification

### Test Telegram
```bash
python scripts/test_telegram_sync.py
```

### Add Top Symbols
```bash
python scripts/add_coinglass_symbols.py
```

## Versioning

- Semantic versioning in `VERSION` file
- Accessible via CLI: `python main.py --version`
- Displayed in UI header

## Notifications

### Telegram
- Configured in `config/exchanges.yaml` under `notifications.telegram`
- Requires bot token and chat ID
- Max 5 signals per message

### Email
- Configured in `config/alerts.yaml`
- Requires SMTP settings

## WebSocket Concurrency

- Dynamic scaling based on latency
- Configurable per exchange:
  - `ws_concurrency`: Base concurrency
  - `ws_max_concurrency`: Max allowed
  - `ws_scale_up_threshold`: Latency threshold for scaling up
  - `ws_scale_down_idle`: Idle time before scaling down

## Error Handling

### Fetch Failures
- Retries with exponential backoff
- Falls back to alternative fetchers (REST → WS → Web)
- Graceful degradation: skips unsupported symbols

### Rate Limits
- Handled by retry logic
- Backoff base: 0.5s (configurable)

### Connection Health Check
- **Automatic**: Every 30 seconds, all enabled exchanges are checked
- **Timeout**: 10 seconds per check
- **Auto-reconnect**: Failed connections automatically reattempted
- **Manual trigger**: "Health Check" button in Connections tab
- **Logging**: All health check events logged to UI Logs tab

### Health Check Features
1. **Timeout detection**: Identifies unresponsive exchanges
2. **Auto-reconnect**: Automatically attempts to restore connection
3. **Status indicators**: Real-time UI indicators (🟢/🔴) per exchange
4. **Manual override**: Button to trigger immediate health check
5. **Comprehensive logging**: All events logged with timestamps

## Logs

- Location: `logs/` directory
- Format: `YYYY-MM-DDTHH:MM:SS [LEVEL] message`
- Levels: INFO, WARNING, ERROR

## CSV Export

- Location: `data/signals/current.csv`
- Columns: symbol, leg_long_exchange, leg_short_exchange, funding_rate_long, funding_rate_short, spread_fund, net_profit, pnl_pct, capital, total_commissions, liquidity_score, funding_interval_minutes, next_funding_long_time, next_funding_short_time, created_at

## Best Practices

1. **Always test with `--run-once`** before enabling continuous mode
2. **Monitor logs** for fetcher failures
3. **Update symbols regularly** using auto-discovery script
4. **Check OKX whitelist** before adding new symbols
5. **Keep config in sync** with exchange API changes
6. **When adding a new exchange:**
   - Add id to `src/data/exchange_registry.py` (`SUPPORTED_EXCHANGES`)
   - Use `fetch_timeout_seconds(ex)` for health/test/reconnect (no per-exchange hardcoded timeouts)
   - Execute API test to verify connectivity
   - Test symbol normalization for each symbol
   - Verify API key permissions (Read access required)
   - Run `scripts/test_api_fetch.py` with real credentials
   - Confirm all symbols return valid data before enabling in production

### Step-by-Step Guide for Adding New Exchange

0. **Register exchange** in `src/data/exchange_registry.py`:
   - Add to `SUPPORTED_EXCHANGES` (REST + WS must match)
   - Add to `PASSPHRASE_EXCHANGES` if API passphrase is required

1. **Add exchange configuration** to `config/exchanges.yaml`

2. **Implement REST fetcher** in `src/data/requests_fetcher.py`:
   - Add `_fetch_[exchange_id]()` method
   - Add exchange to `fetch()` dispatch

3. **Implement WebSocket fetcher** in `src/data/ws_fetcher.py` (**обязательно** для всех подключённых бирж):
   - Add `_fetch_[exchange_id]()` method
   - Add to `handlers` dict (list is driven by `SUPPORTED_WS_EXCHANGES` in `exchange_registry.py`)
   - **Обязательно** заполнять `next_funding_time` через `_build_ws_row()` (API timestamp или `resolve_next_funding_time()`)
   - Добавить unit-тест в `tests/unit/test_ws_fetcher.py` с проверкой `next_funding_time is not None`

4. **Test API connectivity:**
```powershell
poetry run python scripts/test_api_fetch.py
```

5. **Enable exchange** after successful testing

## Adding New Exchange

### Step-by-Step Guide

1. **Add exchange configuration** to `config/exchanges.yaml`:
```yaml
- id: newexchange
  name: New Exchange
  enabled: false  # Start disabled until tested
  priority:
  - rest
  - websocket
  default_commission: 0.0005
  commission: 0.0005
  api_key: your_api_key
  api_secret: your_api_secret
  api_passphrase: your_passphrase  # If required (OKX, BitGet)
  api_url: null
  market_type: futures
  symbol_format: YOUR_FORMAT  # /USDT, -USDT, USDT, etc.
  ws_dynamic: true
  ws_concurrency: 10
  ws_max_concurrency: 20
  ws_timeout: 10.0
  ws_retries: 3
  ws_backoff_base: 0.5
  ws_scale_up_threshold: 0.05
  ws_scale_down_idle: 5.0
```

2. **Implement REST fetcher** in `src/data/requests_fetcher.py`:
```python
def _fetch_newexchange(self, symbols: list[str]) -> list[NormalizedFundingData]:
    """Fetch funding rates from New Exchange API."""
    base_url = "https://api.newexchange.com"
    rows = []
    
    for symbol in symbols:
        base = symbol.split("/")[0]
        # Convert to exchange format based on symbol_format
        exchange_symbol = base + "USDT"  # Example
        
        response = self._session.get(
            f"{base_url}/funding-rates",
            params={"symbol": exchange_symbol},
            timeout=10
        )
        
        if response.status_code != 200:
            raise DataSourceError(f"NewExchange API error: {response.status_code} - {response.text}")
        
        data = response.json()
        
        if data.get("code") != "0" or not data.get("data"):
            logger.warning(f"NewExchange no data for {symbol}")
            continue
        
        result = data["data"][0]
        rows.append(NormalizedFundingData(
            exchange_id="newexchange",
            symbol=symbol,
            funding_rate=float(result.get("fundingRate", 0)),
            mark_price=float(result.get("markPrice", 0)),
            source=self.source_kind,
            funding_interval_minutes=480,
            next_funding_time=resolve_next_funding_time(
                self._parse_next_funding_time(result),
                480,
            ),
        ))
    
    if not rows:
        raise DataSourceError(f"NewExchange returned no data for {symbols}")
    
    return rows

# Add to fetch() dispatch:
if exchange_id == "newexchange":
    return self._fetch_newexchange(symbols)
```

3. **Implement WebSocket fetcher** in `src/data/ws_fetcher.py` (**обязательно**):
```python
async def _fetch_newexchange(self, exchange_id: str, symbol: str) -> NormalizedFundingData:
    # Парсить nextFundingTime из WS payload
    return _build_ws_row(
        exchange_id,
        symbol,
        funding_rate=...,
        mark_price=...,
        next_funding_raw=payload.get("nextFundingTime"),
    )

# handlers + SUPPORTED_WS_EXCHANGES:
"newexchange": self._fetch_newexchange,
```

4. **Test API connectivity:**
```powershell
# Run diagnostic test
poetry run python scripts/test_api_fetch.py

# Expected output:
# NewExchange: [OK] - Fetched X rows
```

5. **Test symbol normalization:**
   - Verify each symbol converts correctly to exchange format
   - Check for 1000XXX leverage token pattern compatibility
   - Test with at least 3 symbols (BTC, ETH, one altcoin)

6. **Enable exchange** after successful testing:
```yaml
enabled: true  # Change from false to true
```

7. **Monitor first production run:**
```powershell
poetry run python main.py --run-once
```

### Status Indicators

After implementing, monitor the exchange status in the UI:

| Status | Meaning | Action |
|--------|---------|--------|
| 🟢 GREEN | REST API working | Ready for production |
| 🟡 YELLOW | WebSocket working, REST failed | Fallback mode, acceptable |
| 🔴 RED | All sources failed | Check API keys, connectivity |

**Troubleshooting RED status:**
1. Verify API keys in `config/exchanges.yaml`
2. Check "Read" permission is enabled
3. Test with `scripts/test_api_fetch.py` (includes all exchanges from config)
4. Check logs for specific error messages
5. Verify symbol format matches exchange requirements

## Troubleshooting

### "All fetchers failed"
- Check API keys
- Verify symbol exists on exchange
- Check exchange status page

### "WebSocket timeout"
- Increase `ws_timeout` in config
- Reduce `ws_concurrency`
- Check network connectivity

### "No data for symbol"
- Symbol not supported on exchange
- Wrong symbol format
- Exchange API outage

## Contributing

1. Follow existing code style
2. Add tests for new features
3. Update documentation
4. Commit messages: `type: description` (feat, fix, docs, etc.)
5. **Before submitting code or pushing:**
   - Run `poetry run ruff check` to fix linting issues
   - Run `pytest tests/` to ensure all tests pass
   - Fix all errors and warnings before committing
6. **Before making any code changes:**
   - Review existing code to understand architecture
   - Ensure changes don't break working functionality
   - Test changes thoroughly before pushing
