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

### Special Cases (Bybit)

#### 1. Renamed Coins
- `MATIC/USDT` → `POLYGONUSDT` (MATIC renamed to POLYGON)

#### 2. Leverage Token Format (Universal Pattern)
Bybit uses prefix `1000` for leveraged tokens. This is an **open-ended pattern** - any coin can have this format:

| Internal Format | Bybit Format | Pattern |
|-----------------|--------------|---------|
| `1000XXX/USDT` | `1000XXXUSDT` | `1000` + any uppercase letters |

**Examples** (any coin can follow this pattern):
- `1000SHIB/USDT` → `1000SHIBUSDT`
- `1000PEPE/USDT` → `1000PEPEUSDT`
- `1000SATS/USDT` → `1000SATSUSDT`
- `1000DOGE/USDT` → `1000DOGEUSDT`
- `1000ANYCOIN/USDT` → `1000ANYCOINUSDT`

**Implementation**: Regex pattern `^1000[A-Z]+$` automatically detects and handles any 1000XXX format.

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
