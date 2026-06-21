# 🎯 ЗАДАЧА: Подключение новой биржи

## 📋 ДАННЫЕ (заполни перед выполнением)

### 1. API Информация
```
Exchange Name: [НАЗВАНИЕ БИРЖИ]
API Base URL: [https://api.exchange.com]
API Key: [ТВОЙ_API_KEY]
API Secret: [ТВОЙ_API_SECRET]
API Passphrase (если есть): [OPTIONAL]
Trading Commission: [0.0001 = 0.01%]
```

### 2. Формат символов
```
Internal Format: BASE/USDT (например, BTC/USDT)
Exchange Format: [ПРИМЕР: BTCUSDT или BTC-USDT-PERP]
Pattern Mask: [НАПРИМЕР: {BASE}USDT или {BASE}-USDT-PERP]

Special Cases (если есть):
- MATIC → POLYGON (как на Bybit)
- 1000XXX → 1000XXX (leverage tokens, универсально)
- Other: [ОПИШИ ЕСЛИ ЕСТЬ]
```

### 3. Whitelist символов (если нужна)
```
Supported Coins: [BTC, ETH, SOL, ... ИЛИ "all symbols"]
Limit: [количество или "none"]
```

---

## ✅ ШАГ 0: Реестр бирж (обязательно)

**Файл**: `src/data/exchange_registry.py`

```python
SUPPORTED_EXCHANGES = frozenset({..., "[exchange_id]"})
# Если нужен passphrase:
PASSPHRASE_EXCHANGES = frozenset({..., "[exchange_id]"})
```

Все списки REST/WS/UI берутся из этого файла. **Не** дублировать хардкод `["binance", "bybit", ...]` в UI.

**Таймауты**: `src/data/connection_utils.py` → `fetch_timeout_seconds(ex)` использует `ex.ws_timeout` для health-check, test connections и reconnect — без веток `if exchange == "bitget"`.

---

## ✅ ШАГ 1: Добавить в RequestsFetcher

**Файл**: `src/data/requests_fetcher.py`

### 1.1 Добавить метод `_fetch_[exchange_id]()`

```python
def _fetch_[exchange_id](self, symbols: list[str]) -> list[NormalizedFundingData]:
    """Fetch funding rates from [Exchange Name] API."""
    base_url = "[API_BASE_URL]"
    rows: list[NormalizedFundingData] = []
    import logging
    logger = logging.getLogger(__name__)
    
    # [OPTIONAL] Whitelist if exchange has limited support
    [exchange_id]_supported = {
        "BTC", "ETH", "SOL",  # ... список монет
    }
    
    for symbol in symbols:
        try:
            # Extract base symbol: BTC/USDT -> BTC
            base = symbol.split("/")[0]
            
            # [OPTIONAL] Skip unsupported symbols
            if base not in [exchange_id]_supported:
                logger.debug(f"[Exchange] does not support {symbol}")
                continue
            
            # Normalize for [Exchange Name] (handles 1000XXX pattern)
            market_symbol = self.normalize_symbol(base, "[exchange_id]")
            
            # Format symbol if needed
            # [EXAMPLE: market_symbol = f"{market_symbol}-USDT-PERP"]
            
            # Fetch funding rate
            response = self._session.get(
                f"{base_url}/[API_ENDPOINT]",
                params={"symbol": market_symbol},  # [ADAPT TO API]
                timeout=10
            )
            
            if response.status_code != 200:
                logger.warning(f"[Exchange] API error for {symbol}: {response.status_code}")
                continue
            
            data = response.json()
            
            # [ADAPT TO API RESPONSE FORMAT]
            if data.get("[ERROR_CODE_FIELD]") != 0 or not data.get("result"):
                logger.debug(f"[Exchange] no data for {symbol}")
                continue
            
            result = data["result"][0]  # [ADAPT IF NEEDED]
            
            row = NormalizedFundingData(
                exchange_id="[exchange_id]",
                symbol=symbol,
                funding_rate=float(result.get("[FUNDING_RATE_FIELD]", 0)),
                mark_price=float(result.get("[MARK_PRICE_FIELD]", 0)),
                source=self.source_kind,
                funding_interval_minutes=480,  # [ADAPT: 8 hours usually]
                next_funding_time=resolve_next_funding_time(
                    self._parse_next_funding_time(result),
                    480,
                ),
            )
            rows.append(row)
            
        except Exception as e:
            logger.warning(f"Failed to fetch {symbol} from [Exchange]: {e}")
            continue
    
    return rows
```

### 1.2 Добавить в метод `fetch()`

```python
def fetch(self, exchange_id: str, symbols: list[str]) -> list[NormalizedFundingData]:
    """Fetch funding rates using direct API calls."""
    if exchange_id == "binance":
        return self._fetch_binance(symbols)
    elif exchange_id == "bybit":
        return self._fetch_bybit(symbols)
    elif exchange_id == "okx":
        return self._fetch_okx(symbols)
    elif exchange_id == "[exchange_id]":  # ← ДОБАВЬ
        return self._fetch_[exchange_id](symbols)
    else:
        raise DataSourceError(f"Unsupported exchange: {exchange_id}")
```

### 1.3 [OPTIONAL] Добавить alias если нужно

```python
# В классе RequestsFetcher
SYMBOL_ALIASES = {
    "MATIC": "POLYGON",  # MATIC renamed to POLYGON on some exchanges
    # [ADD YOUR ALIAS HERE IF NEEDED]
}
```

---

## ✅ ШАГ 1.5: WebSocket fetcher (обязательно)

**Файл**: `src/data/ws_fetcher.py`

Для **каждой** подключённой биржи нужен WS-обработчик с временем до фандинга:

```python
async def _fetch_[exchange_id](self, exchange_id: str, symbol: str) -> NormalizedFundingData:
    # Подписка на ticker / funding channel биржи
    # ...
    return _build_ws_row(
        exchange_id,
        symbol,
        funding_rate=_parse_float(data.get("fundingRate"), "funding_rate"),
        mark_price=_parse_float(data.get("markPrice"), "mark_price"),
        next_funding_raw=data.get("nextFundingTime"),  # или nextFundTime
    )

# В классе WebSocketFetcher.fetch() — handlers:
"[exchange_id]": self._fetch_[exchange_id],

# Реестр: добавить id в SUPPORTED_EXCHANGES (exchange_registry.py)
```

**Тест** (`tests/unit/test_ws_fetcher.py`):

```python
@pytest.mark.asyncio
async def test_[exchange_id]_ws_fetch() -> None:
    # mock ws_connect ...
    rows = await WebSocketFetcher(timeout=5.0).fetch("[exchange_id]", "BTC/USDT")
    assert rows[0].next_funding_time is not None
```

---

## ✅ ШАГ 2: Добавить в config/exchanges.yaml

```yaml
- id: [exchange_id]
  name: [Exchange Name]
  enabled: true
  priority:
  - rest
  - websocket  # [IF YOU HAVE WS FETCHER]
  default_commission: 0.0001  # [YOUR COMMISSION]
  commission: 0.0001
  api_key: YOUR_API_KEY
  api_secret: YOUR_API_SECRET
  api_passphrase: YOUR_PASSPHRASE  # [IF REQUIRED]
  api_url: null
  market_type: futures
  ws_dynamic: false  # [IF YOU HAVE WS]
  ws_concurrency: 10
  ws_max_concurrency: 20
  ws_timeout: 5.0
  ws_retries: 2
  ws_backoff_base: 0.5
  ws_scale_up_threshold: 0.05
  ws_scale_down_idle: 5.0
  symbol_format: [USDT or -USDT-SWAP etc]
```

---

## ✅ ШАГ 3: Обновить тесты

### 3.0 Parity (`tests/unit/test_exchange_parity.py`)

Убедиться, что новая биржа есть в `SUPPORTED_EXCHANGES` и есть методы `_fetch_[id]` в REST и WS.

### 3.1 REST mock (`tests/unit/test_[exchange_id]_rest_fetch.py` или общий файл)

```python
@respx.mock
def test_[exchange_id]_rest_fetch():
    # mock HTTP, assert funding_rate, mark_price, next_funding_time
```

### 3.2 Health check (`tests/unit/test_health_check.py`)

```python
async def test_health_check_success_[exchange_id](...):
    # enabled exchange, assert fetch_many called, indicator GREEN
```

### 3.3 Скрипт (`scripts/test_api_fetch.py`)

```python
async def test_[exchange_id]_fetch():
    """Test fetching funding data from [Exchange Name] with API credentials."""
    from src.data.requests_fetcher import RequestsFetcher
    from src.data.models import ExchangeConfig
    
    # Config
    config = ExchangeConfig(
        id="[exchange_id]",
        name="[Exchange Name]",
        enabled=True,
        priority=["rest"],
        default_commission=0.0001,
        commission=0.0001,
        api_key="YOUR_API_KEY",  # [USE ENV OR TEST KEYS]
        api_secret="YOUR_API_SECRET",
        api_passphrase=None,
    )
    
    # Test symbols
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    
    # Fetch
    fetcher = RequestsFetcher(config)
    results = await asyncio.to_thread(fetcher.fetch, "[exchange_id]", symbols)
    
    # Assert
    assert len(results) > 0, "No data fetched"
    for result in results:
        assert result.exchange_id == "[exchange_id]"
        assert result.symbol in symbols
        assert result.funding_rate is not None
        print(f"{result.symbol}: FR={result.funding_rate}, MP={result.mark_price}")
    
    print(f"✅ [Exchange Name] fetch test passed: {len(results)} symbols")
```

### 3.4 Добавить в main() скрипта

```python
async def main():
    print("Testing API fetchers...")
    await test_binance_fetch()
    await test_bybit_fetch()
    await test_okx_fetch()
    await test_[exchange_id]_fetch()  # ← ДОБАВЬ
    print("All tests passed!")
```

---

## ✅ ШАГ 4: Проверка

### 4.1 Запустить тесты
```bash
python scripts/test_api_fetch.py
```

**Ожидаемый результат**:
```
✅ [Exchange Name] fetch test passed: 3 symbols
```

### 4.2 Запустить полный цикл
```bash
python main.py --run-once
```

**Ожидаемый результат**:
```
[cycle_complete] signals=10
```

### 4.3 Проверить CSV
```bash
Get-Content data\signals\current.csv | Select-String "[exchange_id]"
```

**Ожидаемый результат**: Сигналы с участием новой биржи

---

## ✅ ШАГ 5: Документация

### 5.1 Обновить RULES.md

```markdown
### [Exchange Name]

- **Format**: `[FORMAT]` (example: `[EXAMPLE]`)
- **Whitelist**: [YES/NO] - [DETAILS]
- **Special Cases**: [NONE or DETAILS]
```

### 5.2 Обновить SYMBOL_NORMALIZATION.md

```markdown
| Exchange | Format | Example |
|----------|--------|---------|
| [Exchange Name] | `[FORMAT]` | `[EXAMPLE]` |
```

---

## 📊 ЧЕК-ЛИСТ ЗАВЕРШЕНИЯ

- [ ] Id добавлен в `src/data/exchange_registry.py` (`SUPPORTED_EXCHANGES`)
- [ ] UI Add Exchange использует `SUPPORTED_EXCHANGES` (не хардкод списка)
- [ ] Health/test/reconnect используют `fetch_timeout_seconds(ex)`
- [ ] Метод `_fetch_[exchange_id]()` добавлен в `RequestsFetcher`
- [ ] `next_funding_time` заполняется в REST (parse + `resolve_next_funding_time`)
- [ ] Метод `_fetch_[exchange_id]()` добавлен в `ws_fetcher.py`
- [ ] Биржа добавлена в `handlers` ws_fetcher + `SUPPORTED_EXCHANGES`
- [ ] Тест `test_exchange_parity` проходит для всех бирж
- [ ] Тест `test_[exchange_id]_rest_fetch` (respx)
- [ ] Тест `test_health_check_success_[exchange_id]`
- [ ] Тест `test_[exchange_id]_ws_fetch()` проверяет `next_funding_time`
- [ ] Метод вызывается из `fetch()`
- [ ] Конфиг добавлен в `exchanges.yaml`
- [ ] API ключи сохранены (не коммитить!)
- [ ] Тест `test_[exchange_id]_fetch()` добавлен
- [ ] Тесты проходят успешно
- [ ] `--run-once` работает без ошибок
- [ ] Сигналы генерируются с новой биржей
- [ ] Документация обновлена (RULES.md, SYMBOL_NORMALIZATION.md)
- [ ] Commit: `feat: add [Exchange Name] integration`

---

## 🚀 ПРИМЕР ВЫПОЛНЕНИЯ

```bash
# 1. Измени файлы
# src/data/requests_fetcher.py
# config/exchanges.yaml
# scripts/test_api_fetch.py

# 2. Протестируй
python scripts/test_api_fetch.py

# 3. Запусти полный цикл
python main.py --run-once

# 4. Проверь результат
Get-Content data\signals\current.csv | Select-String "[exchange_id]"

# 5. Коммит
git add -A
git commit -m "feat: add [Exchange Name] integration"
git push origin master
```

---

## ⚠️ ТИПОВЫЕ ПРОБЛЕМЫ

### "Unsupported exchange"
**Решение**: Добавь условие в `fetch()` метод

### "API error: 403"
**Решение**: Проверь API ключи и права доступа

### "No data for symbol"
**Решение**: Проверь формат символа и whitelist

### "Index out of range"
**Решение**: Проверь структуру ответа API (result field)

---

**Готово! Новая биржа подключена.** ✅
