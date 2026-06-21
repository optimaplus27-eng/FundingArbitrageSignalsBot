# CoinGlass Fallback для Funding Rates

## Обзор

Бот автоматически использует CoinGlass FrArbitrage как fallback источник funding rates, когда биржевые API возвращают `funding_rate=0` или пустые данные.

## Проблема

Некоторые тикеры (особенно low-cap токены вроде H/USDT, ESPORTS/USDT) не возвращают корректные funding rates через API бирж:
- Binance/Bybit/OKX возвращают `fundingRate: 0`
- CCXT не получает данные для редких пар
- Бот не генерирует арбитражные сигналы

## Решение

### Архитектура

```
┌─────────────────────────────────────────────────────────────┐
│                   Fallback Adapter                          │
├─────────────────────────────────────────────────────────────┤
│  1. REST API (Binance, Bybit, OKX, Bitget) ← Primary       │
│     ↓ (если funding_rate = 0)                               │
│  2. WebSocket Fallback                                       │
│     ↓ (если >50% нулевых rates)                             │
│  3. CoinGlass Scraper ← Fallback                            │
└─────────────────────────────────────────────────────────────┘
```

### Логика активации

CoinGlass используется когда:
1. **>50% символов** имеют `funding_rate ≈ 0` (< 0.00001)
2. **Все rates одинаковы** (подозрительно)
3. REST API вернул пустые данные

### Компоненты

#### 1. `CoinGlassFundingFetcher` (`src/data/fetchers.py`)
```python
class CoinGlassFundingFetcher(BaseFetcher):
    """Fallback fetcher using CoinGlass FrArbitrage."""
    
    async def fetch(exchange_id, symbols) -> list[NormalizedFundingData]:
        # Парсит CoinGlass FrArbitrage страницу
        # Возвращает funding rates для каждой ноги арбитража
```

#### 2. `parse_coinglass_funding_rates()` (`scripts/coinglass_scraper.py`)
```python
async def parse_coinglass_funding_rates(
    symbols: list[str],
    top_n: int = 20
) -> list[CoinGlassFundingRow]:
    """
    Парсит таблицу FrArbitrage:
    - Symbol
    - Long/Short exchanges
    - Long/Short funding rates
    - Spread, PNL%, Open Interest
    - Time to settlement
    """
```

#### 3. Fallback логика (`src/data/fallback_adapter.py`)
```python
# Методы для CoinGlass fallback:
_find_zero_funding_symbols()      # Находит символы с нулевым funding
_should_use_coinglass()           # Проверяет условия активации
_fetch_from_coinglass()           # Запрашивает CoinGlass
_merge_coinglass_rows()           # Объединяет данные
```

## Данные из CoinGlass

| Поле | Формат | Пример |
|------|--------|--------|
| Symbol | String | `H/USDT` |
| Long Exchange | String | `binance` |
| Short Exchange | String | `bitget` |
| Long Funding Rate | Float | `-0.00175` |
| Short Funding Rate | Float | `0.00175` |
| Spread | Float | `0.0035` (0.35%) |
| PNL % | Float | `765.31` |
| Open Interest | Float | `16250000` ($16.25M) |
| Settlement Time | String | `00:06:26` |

## Кэширование

- **TTL**: 60 секунд
- **Ключ**: отсортированный список символов
- **Метод очистки**: `fetcher.clear_cache()`

## Конфигурация

Не требуется. CoinGlass активируется автоматически при необходимости.

### Опционально: отключить CoinGlass

```yaml
# config/exchanges.yaml
notifications:
  coinglass_fallback_enabled: false  # Отключить fallback
```

## Логи

```
INFO Detected 5 symbols with zero funding, trying CoinGlass fallback
INFO Navigating to CoinGlass FrArbitrage for funding rates...
INFO CoinGlass fallback: fetched 10 rows for binance
INFO Merged 3 CoinGlass rows into original data
```

## Ограничения

| Ограничение | Решение |
|-------------|---------|
| Headless browser (медленнее API) | Кэширование 60s |
| Зависит от структуры CoinGlass | Мониторинг изменений |
| Требует Playwright | Установлен в зависимостях |
| Нет mark_price из CoinGlass | Используем оригинальный из API |

## Тесты

```bash
# Запустить тесты CoinGlass fallback
pytest tests/unit/test_coinglass_fallback.py -v

# Все тесты проекта
pytest tests/ -q
```

## Пример использования

```python
from src.data.fallback_adapter import FallbackAdapter

adapter = FallbackAdapter.from_yaml("config/exchanges.yaml")

# Автоматически использует CoinGlass при необходимости
data = await adapter.fetch_many("binance", ["H/USDT", "ESPORTS/USDT"])

# Проверить источник данных
for row in data:
    print(f"{row.symbol}: {row.funding_rate} (source: {row.source.value})")
    # source: "web" для CoinGlass данных
```

## Отличия от Coinglass Symbol Discovery

| Функция | Symbol Discovery | Funding Fallback |
|---------|------------------|------------------|
| Цель | Получить список символов | Получить funding rates |
| Частота | Каждые 30 минут | При каждом fetch (при необходимости) |
| Триггер | По расписанию | При funding_rate=0 |
| Данные | Только символы | Полные funding rates |

## Будущие улучшения

- [ ] Прямой API CoinGlass (если станет доступен)
- [ ] Парсинг дополнительных метрик (volume, OI по биржам)
- [ ] Кэширование на уровне проекта (Redis)
- [ ] Поддержка других источников (Laevitas, Skew)
