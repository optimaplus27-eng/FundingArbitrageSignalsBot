# Funding Arbitrage Signals Bot

Async funding-rate arbitrage signal generator (no trade execution).

**Version: 1.2.0-MVP**

## Status: MVP Production Ready ✅

**97 tests passing** | Production-ready with real data | 4 exchanges (binance, bybit, okx, bitget) | Real-time signals

## 🔒 Security First

**IMPORTANT:** This bot requires API credentials. Follow these security practices:

1. **Never commit secrets to git** - All API keys/secrets must be in `.env` file
2. **Use placeholders in config** - `config/exchanges.yaml` uses `${VAR_NAME}` syntax
3. **Run security check before first run**:
   ```bash
   python scripts/security_check.py
   ```
4. **Rotate exposed keys immediately** - If you previously committed secrets

### Quick Setup

```bash
# 1. Copy environment template
cp .env.example .env

# 2. Edit .env with your real API credentials
#    Get API keys from: binance.com, bybit.com, okx.com, bitget.com

# 3. Run security validation
python scripts/security_check.py

# 4. Start the bot
python main.py --ui
```

See [docs/MVP_STATUS.md](docs/MVP_STATUS.md) for detailed security checklist.

## Quick Start

### Option 1: Docker (Recommended for Production)

```bash
# Build and run UI mode (http://localhost:8080)
docker-compose up -d

# Run single cycle (CLI mode)
docker-compose run --rm funding-bot-cli

# View logs
docker-compose logs -f

# Stop
docker-compose down
```

**See [DOCKER_DEPLOYMENT.md](docs/DOCKER_DEPLOYMENT.md) for full Docker guide.**

### Option 2: Local Installation

```bash
# Install dependencies
pip install poetry
poetry install

# UI mode (http://localhost:8080)
python main.py

# CLI mode - one cycle
python main.py --run-once

# Check version
python main.py --version

# Run tests
pytest tests/ -q

# Test arbitrage detection
pytest tests/integration/test_arbitrage_demo.py -v -s
```

### Option 3: Console Commands (After poetry install)

```bash
# UI mode
funding-bot

# CLI mode - single cycle
funding-bot-cli

# Direct Python
python main.py
```

### Project Rules

**Port Configuration:**
- **Default UI port: 8080** (configured in `main.py`)
- Always use `python main.py --port 8080` or just `python main.py`
- Do NOT change ports across the codebase
- Dockerfile exposes port 8080

**UI Access:**
- Open http://localhost:8080 in browser

### Web UI: Symbols Tab

Добавляйте монеты просто указав тикер (без `/USDT`):
- Вводите: `BTC`, `ETH`, `SOL`
- Система автоматически добавит: `BTC/USDT`, `ETH/USDT`, `SOL/USDT`

## Features

✅ **4 Exchanges**: binance, bybit, okx, bitget  
✅ **Configurable Symbols**: BTC, ETH, SOL + custom via UI (input: `BTC` → saved as `BTC/USDT`)  
✅ **Symbol Format Normalization**: Support `/USDT`, `-USDT`, `USDT`, `.USDT.P` per-exchange  
✅ **Arbitrage Signals**: Pairwise funding rate comparison with ROI calculation  
✅ **WebSocket Fetcher**: Async, with dynamic autoscaling + exponential backoff  
✅ **Fallback Chain**: REST → WebSocket → CoinGlass (graceful degradation)  
✅ **CoinGlass Fallback**: Auto-uses CoinGlass when API returns funding_rate=0 or empty data  
✅ **Per-Exchange Config**: Tunable concurrency, timeout, retries, autoscaling, symbol format  
✅ **Web UI**: NiceGUI dashboard for settings + symbol management  
✅ **CSV Export**: Save signals to data/signals/  
✅ **Email/Telegram**: Alert notifications (configured in config/alerts.yaml)
✅ **Docker Support**: Multi-stage build with pre-flight checks  
✅ **CLI Commands**: `funding-bot`, `funding-bot-cli` for easy startup

## Example Arbitrage Signal

```
BTC/USDT: Buy (Long) on bybit @ FR=0.0005, Sell (Short) on binance @ FR=0.0002
  Spread: 0.015% per day → $2 profit on $10k per leg → ROI: 1.0%
```

## Architecture

Example `config/exchanges.yaml` snippet — per-exchange WebSocket tuning + symbol format

```yaml
exchanges:
  - id: binance
    name: Binance
    enabled: true
    priority: [rest, websocket, web]
    default_commission: 0.0004
    commission: 0.0004
    symbol_format: /USDT          # Binance uses BTC/USDT format
    ws_dynamic: true              # enable dynamic autoscaling of websocket fetch concurrency
    ws_concurrency: 10            # base websocket concurrency for this exchange
    ws_max_concurrency: 20        # maximum allowed concurrent websocket fetches
    ws_timeout: 5.0               # per-symbol websocket timeout (seconds)
    ws_retries: 2                 # retry attempts on websocket failures
    ws_backoff_base: 0.5          # base seconds for exponential backoff
    ws_scale_up_threshold: 0.05
    ws_scale_down_idle: 5.0
```

### Symbol Format Support

Each exchange can use different symbol formats. The system automatically converts to standard `BTC/USDT` format:

| Format | Example | Exchanges | Config Value |
|--------|---------|-----------|--------------|
| Standard | `BTC/USDT` | Binance, Kraken | `/USDT` |
| Dash | `BTC-USDT` | OKX, some others | `-USDT` |
| No separator | `BTCUSDT` | Bybit | `USDT` |
| With suffix | `BTC-USDT.P` | Deribit | `.USDT.P` |

Set `symbol_format` per exchange to tune symbol normalization.

## Diagnostics & Metrics

The system collects runtime diagnostics metrics for WebSocket fetcher performance monitoring.

### Metrics Collected

- **Peak Concurrency**: Maximum number of simultaneous WebSocket requests per exchange
- **Scale Events**: Count and history of autoscaling events (scale-up/scale-down)
- **Concurrency Snapshots**: Real-time concurrency usage over time

### Viewing Metrics

#### Via Web UI

Open http://localhost:8080 and navigate to the **Metrics** tab:
- Summary cards showing peak concurrency and scale events per exchange
- Recent scale event history with timestamps
- Auto-refresh every 5 seconds

#### Via Logs

When fetch operations complete, diagnostic info is logged:

```
INFO diagnostics exchange=binance peak_concurrency=15 scale_events_count=3
```

Scale events are also logged when they occur:

```
INFO scale_event exchange=binance direction=up from=10 to=20
```

#### Programmatically

```python
from src.utils.metrics import get_metrics_text_summary, get_metrics

# Get text summary for CLI/logs
print(get_metrics_text_summary())

# Async API for detailed data
metrics = get_metrics()
peak = await metrics.get_peak_concurrency("binance")
events = await metrics.get_scale_events("binance", last_n=10)
```

#### Via Fetcher

```python
fetcher = DefaultWSFetcher(...)
diag = await fetcher.log_diagnostics("binance")
summary = fetcher.get_diagnostics_summary("binance")  # sync string
```

### Configuration

WebSocket scaling parameters in `config/exchanges.yaml`:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `ws_dynamic` | `true` | Enable dynamic autoscaling |
| `ws_concurrency` | `10` | Base concurrent requests |
| `ws_max_concurrency` | `20` | Maximum concurrent requests |
| `ws_scale_up_threshold` | `0.05` | Wait time (s) to trigger scale-up |
| `ws_scale_down_idle` | `5.0` | Idle time (s) before scale-down |

## CoinGlass Fallback

The bot automatically uses CoinGlass FrArbitrage as a fallback when exchange APIs return `funding_rate=0` or empty data.

### How It Works

1. **Primary sources**: REST API → WebSocket (per exchange)
2. **Fallback trigger**: When >50% of symbols have zero funding rates
3. **CoinGlass fetch**: Parses funding rates from CoinGlass FrArbitrage page
4. **Merge**: Replaces zero-rate data with CoinGlass values

### Benefits

- ✅ Captures arbitrage opportunities for low-cap tokens (H/USDT, ESPORTS/USDT, etc.)
- ✅ No configuration needed — automatic fallback
- ✅ Cached for 60 seconds to avoid excessive scraping

### Limitations

- Requires Playwright (`playwright` package)
- Headless browser scraping (slower than API)
- CoinGlass page structure changes may break scraper

### Example Log Output

```
INFO Detected 5 symbols with zero funding, trying CoinGlass fallback
INFO CoinGlass fallback: fetched 10 rows for binance
INFO CoinGlass parsing successful: 15 symbols updated
```
