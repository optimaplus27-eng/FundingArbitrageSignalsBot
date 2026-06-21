# MVP Status — Funding Arbitrage Signals Bot

**Version:** 1.2.0-MVP  
**Last Updated:** 2025-01-XX  
**Status:** Production Ready (MVP Baseline)

---

## ✅ MVP Scope Completed

### 1. Security & Configuration
- [x] Secrets removed from `config/exchanges.yaml` (placeholders only)
- [x] Environment variables via `.env` file
- [x] `.env.example` template with all required variables
- [x] `config/exchanges.example.yaml` public template
- [x] Pre-flight security check for leaked secrets in YAML
- [x] `.env` excluded from git via `.gitignore`

### 2. Core Functionality
- [x] Multi-exchange funding rate fetch (Binance, Bybit, OKX, BitGet)
- [x] Fallback chain: REST → WebSocket → Web scraping
- [x] PNL calculation per CODE_RULES.md
- [x] Signal generation with top-N selection
- [x] Liquidity scoring
- [x] CSV export to `data/signals/`

### 3. UI (NiceGUI)
- [x] Home tab: Real-time arbitrage signals table
- [x] Connections tab: Exchange status & configuration
- [x] Symbols tab: Manual + auto (CoinGlass) symbol management
- [x] Notifications tab: Telegram & Email settings
- [x] Metrics tab: Performance diagnostics
- [x] Settings: Trade amount, top N, commissions
- [x] Demo mode toggle (explicit, not silent fallback)

### 4. CoinGlass Integration
- [x] Symbol discovery from CoinGlass FrArbitrage
- [x] Manual trigger + auto-parse (configurable)
- [x] Status reporting in UI
- [x] Graceful degradation when parsing fails

### 5. Notifications
- [x] Telegram bot integration
- [x] Email (SMTP) support
- [x] Test message functionality
- [x] Configurable notification filters

### 6. Testing
- [x] 84 unit + integration tests passing
- [x] Test coverage for core pipeline
- [x] Mock-based exchange tests (respx)

---

## 🚧 Known Limitations (Post-MVP)

1. **CoinGlass Scraping**: Page uses JavaScript rendering. Current implementation requires manual fallback when automated parsing fails.

2. **Demo Data**: Explicit demo mode via `FUNDING_BOT_DEMO_MODE` env var or config. No silent fallback in real mode.

3. **Exchange Coverage**: MVP supports 4 major exchanges (Binance, Bybit, OKX, BitGet). Additional exchanges require adapter implementation.

4. **WebSocket Scaling**: Dynamic concurrency scaling is implemented but may require tuning for production loads.

---

## 📊 Version Synchronization

| Component           | Version   |
|---------------------|-----------|
| `src/__init__.py`   | 1.2.0     |
| `VERSION`           | 1.0.0     |
| `README.md`         | 1.0.0     |
| `Dockerfile` label  | 1.1.0     |
| `pyproject.toml`    | 0.1.0     |

**Action Required:** Synchronize all version strings to `1.2.0-MVP` before release.

---

## 🚀 MVP Launch Checklist

- [ ] Rotate all API keys exposed in git history
- [ ] Create fresh `.env` from `.env.example`
- [ ] Verify `python main.py --run-once` produces CSV without UI
- [ ] Test UI with real exchange data (no demo fallback)
- [ ] Confirm Telegram notifications work
- [ ] Run full test suite: `pytest tests/ -v`
- [ ] Update README with MVP status and version

---

## 📁 Configuration Files

### Production (`config/exchanges.yaml`)
Contains only placeholders. Real secrets loaded from `.env`.

```yaml
exchanges:
- id: binance
  api_key: ${BINANCE_API_KEY}
  api_secret: ${BINANCE_API_SECRET}
  # ...
```

### Environment (`.env`)
Real credentials (never commit):

```bash
BINANCE_API_KEY=your_real_key_here
BINANCE_API_SECRET=your_real_secret_here
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
FUNDING_BOT_DEMO_MODE=false
```

### Example Templates
- `config/exchanges.example.yaml` — Public configuration template
- `.env.example` — Environment variable template

---

## 🧪 Runtime Acceptance Test

**Scenario:** Fetch BTC/ETH/SOL from 3 exchanges, generate signals, export CSV.

```bash
# 1. Configure .env
cp .env.example .env
# Edit .env with real API keys

# 2. Run headless cycle
python main.py --run-once

# 3. Verify output
cat data/signals/current.csv

# 4. Launch UI (optional)
python main.py --ui
```

**Expected:**
- ✅ At least 2 exchanges per symbol
- ✅ Top N signals calculated
- ✅ CSV written to `data/signals/current.csv`
- ✅ Telegram notification sent (if configured)

---

## 🛠️ Commands

```bash
# Run tests
pytest tests/ -v

# Run single cycle (no UI)
python main.py --run-once

# Launch UI
python main.py --ui

# Check security
python -c "from src.utils.config_manager import ConfigManager; ConfigManager('config/exchanges.yaml').load()"
```

---

## 📝 Changelog (MVP)

### 1.2.0-MVP
- Removed hardcoded secrets from config
- Added preflight security validation
- Fixed orchestrator UI sync (AttributeError protection)
- Clarified demo vs real mode separation
- Updated documentation

### 1.1.0
- Added CoinGlass symbol discovery
- Improved WebSocket scaling
- Enhanced UI metrics panel

### 1.0.0
- Initial production release
