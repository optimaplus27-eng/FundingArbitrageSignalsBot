# Roadmap: Funding Arbitrage Signal Generator

## Phase 0: MVP ✅ COMPLETE

**Status**: Production-ready with core features  
**Tests**: 46 passing  
**Exchanges**: 3 (binance, bybit, okx)  
**Symbols**: Manual config (default: BTC/USDT, ETH/USDT, SOL/USDT)

### Features Delivered
- ✅ BaseFetcher pattern (REST, WebSocket, Custom adapters)
- ✅ FallbackAdapter with per-exchange configuration
- ✅ Dynamic WebSocket autoscaling (concurrent symbol fetches)
- ✅ Exponential backoff + retry logic
- ✅ Signal generation pipeline (fetch → normalize → metrics → signals)
- ✅ CSV export + email/Telegram notifications
- ✅ Per-exchange WebSocket tuning (concurrency, timeout, retries, scaling thresholds)
- ✅ Unit + integration test suite

### Configuration Available
```yaml
ws_dynamic: true                # Enable autoscaling
ws_concurrency: 10              # Base parallel fetches
ws_max_concurrency: 20          # Autoscale ceiling
ws_timeout: 5.0                 # Per-symbol timeout
ws_retries: 2                   # Retry attempts
ws_backoff_base: 0.5            # Exponential backoff base
ws_scale_up_threshold: 0.05     # Scale-up wait time threshold (seconds)
ws_scale_down_idle: 5.0         # Scale-down cooldown (seconds)
```

---

## Phase 1: Expand to 15 Exchanges

**Estimated Effort**: 2–3 working days  
**Priority**: High  

### Tasks
- [ ] Add 12 more exchanges to config (Kraken, FTX, Deribit, Gateio, Huobi, Kucoin, Upbit, OKX-perpetual, Bitfinex, Bitmex, Bybit-testnet, Binance-testnet)
- [ ] Update `config/exchanges.yaml` with exchange-specific commission rates
- [ ] Verify WebSocket availability per exchange (some may require REST fallback)
- [ ] Test fallback chain behavior with mixed REST/WebSocket sources
- [ ] Update documentation with 15-exchange status

### Deliverables
- Expanded `config/exchanges.yaml` (15 exchanges)
- Updated test coverage (cross-exchange validation)
- Integration test for 15-exchange concurrent fetch

---

## Phase 2: Symbol Discovery & Auto-Configuration

**Estimated Effort**: 2–3 working days  
**Priority**: High  

### Tasks
- [ ] Create `scripts/discover_symbols.py` to fetch all USDT-futures pairs per exchange
- [ ] Add `SymbolManager` class to cache discovered symbols in `data/symbols_cache.json`
- [ ] Implement symbol auto-update trigger (e.g., weekly cron job)
- [ ] Add symbol filtering rules (min volume, min liquidity, stability)
- [ ] Extend `config/exchanges.yaml` with `symbol_filter` rules per exchange

### Deliverables
- Symbol discovery script (non-blocking background task)
- `data/symbols_cache.json` with all discovered symbols
- Dynamic symbol update mechanism
- Unit tests for SymbolManager

---

## Phase 3: WebSocket Pooling & Batch Optimization

**Estimated Effort**: 3–5 working days  
**Priority**: Medium  

### Tasks
- [ ] Implement shared WebSocket pool per exchange (reduce connection overhead)
- [ ] Add WS connection recycling logic (reconnect after N messages or T seconds)
- [ ] Batch multiple symbols into single WS subscription (where supported)
- [ ] Add per-exchange WS message rate limiting
- [ ] Implement backpressure handling for high-volume streams

### Deliverables
- `src/data/ws_pool.py` (WebSocket pool manager)
- Connection pooling logic integrated into DefaultWSFetcher
- Performance benchmarks (fetch latency, connection reuse)

---

## Phase 4: Production Infrastructure & Scaling

**Estimated Effort**: 4–7 working days  
**Priority**: Medium  

### Tasks
- [ ] Containerize with Docker (multi-stage build)
- [ ] Add Kubernetes manifests (StatefulSet for stateful fetch jobs)
- [ ] Implement centralized metrics collection (Prometheus exporter)
- [ ] Add distributed tracing (Jaeger integration)
- [ ] Setup CI/CD pipeline with GitHub Actions
- [ ] Add health checks & liveness probes
- [ ] Load test with 15 exchanges + 1000+ symbols

### Deliverables
- Dockerfile with optimized Python 3.12 image
- K8s manifests with auto-scaling policies
- Prometheus metrics endpoint
- CI/CD workflow file
- Performance report (latency p50/p95/p99, throughput)

---

## Phase 5: Advanced Features (Optional)

**Priority**: Low (post-MVP scaling)

### Potential Features
- [ ] Machine learning signal weighting (SVM/XGBoost for spread prediction)
- [ ] Liquidity adjustment layer (avoid thin orderbooks)
- [ ] Execution simulation & backtest framework
- [ ] Real-time position monitoring (read-only, no trading)
- [ ] Alert aggregation & deduplication (reduce noise)
- [ ] Multi-account portfolio view (aggregate signals across accounts)
- [ ] API rate limit prediction & optimization

---

## Milestones

| Phase | Exchanges | Symbols | Test Coverage | Status |
|-------|-----------|---------|---------------|--------|
| 0 (MVP) | 3 | ~9 | 46 tests | ✅ Complete |
| 1 | 15 | ~50 | 55+ tests | ⏳ Pending |
| 2 | 15 | 1000+ | 65+ tests | ⏳ Pending |
| 3 | 15 | 1000+ | 70+ tests | ⏳ Pending |
| 4 | 15 | 1000+ | 75+ tests + perf | ⏳ Pending |

---

## Implementation Notes

### Phase 1 Start Checklist
- [ ] Verify all 15 exchanges support USDT-futures
- [ ] Document commission rates per exchange
- [ ] Test each exchange's REST API availability (no WS required for MVP Phase 1)
- [ ] Add fallback to REST for exchanges without WS support

### Phase 2 Dependencies
- Phase 1 must be complete (15 exchanges configured)
- Symbol discovery requires stable REST API access

### Phase 3 Complexity
- WebSocket pooling requires careful error handling (connection drops, message loss)
- Test WS pool behavior under network faults

### Phase 4 Requirements
- Production Kubernetes cluster (local or cloud)
- Prometheus + Grafana for monitoring
- Docker registry (DockerHub or private)

---

## Questions?

Refer to [QUICKSTART.md](QUICKSTART.md) for MVP instructions or [CODE_RULES.md](CODE_RULES.md) for architecture decisions.
