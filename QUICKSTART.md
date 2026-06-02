# Quick Start MVP

Минимально работающий продукт для генерации сигналов арбитража Funding Rate.

## Требования

- Python 3.11+
- Зависимости устанавливаются через: `pip install -e .`

## Быстрый запуск

### Вариант 1: Демо с мок-данными (БЕЗ интернета)

```bash
python scripts/run_mvp_demo.py
```

Показывает 3 арбитражных сигнала на BTC, ETH, SOL с расчетом прибыли.

### Вариант 2: Единый цикл с реальными биржами (требует интернет)

```bash
python main.py --run-once
```

Подключается к Binance, Bybit, OKX через CCXT и генерирует реальные сигналы.

### Вариант 3: Web UI (рекомендуется)

```bash
python main.py
```

Открывает браузер по адресу http://localhost:8080 с вкладками:

- **Home** — Top 10 арбитражных opportunities с автоматическим обновлением каждые 30 секунд
- **Settings** — Настройки бирж, комиссий и сумм сделок
- **Symbols** — Управление списком символов (BTC, ETH, SOL и т.д.)
- **Metrics** — Метрики производительности и диагностика

На вкладке **Home** отображаются:
- Summary карточки: Best Opportunity, Avg Profit, Total Signals
- Таблица с топ-10 монетами по net profit
- Сортировка по всем колонкам
- Кнопка ручного обновления

### Вариант 4: Тесты

```bash
# Все тесты
python -m pytest tests/ -q

# Только unit тесты
python -m pytest tests/unit -q

# Интеграционный демо-тест
python -m pytest tests/integration/test_arbitrage_demo.py -v -s
```

## Конфигурация

### config/exchanges.yaml
Текущая конфигурация содержит 3 биржи:
- **binance**: ws_dynamic=true, ws_concurrency=10, ws_max_concurrency=20
- **bybit**: ws_dynamic=true, ws_concurrency=10, ws_max_concurrency=20  
- **okx**: ws_dynamic=true, ws_concurrency=10, ws_max_concurrency=20

Параметры WebSocket fetcher:
- `ws_dynamic`: Включить автоматическое масштабирование параллелизма (по умолчанию true)
- `ws_concurrency`: Базовое число параллельных соединений
- `ws_max_concurrency`: Максимальное число параллельных соединений при scale-up
- `ws_timeout`: Таймаут на символ (сек)
- `ws_retries`: Повторные попытки при ошибке
- `ws_backoff_base`: Базовое время ожидания между повторами (сек)

Пример:
```yaml
exchanges:
  - id: binance
    name: Binance
    enabled: true
    priority: [rest, websocket, web]
    default_commission: 0.0004
    ws_dynamic: true
    ws_concurrency: 10
    ws_max_concurrency: 20
    ws_timeout: 5.0
    ws_retries: 2
    ws_backoff_base: 0.5
```

## Архитектура MVP

### Компоненты

1. **FallbackAdapter** (`src/data/fallback_adapter.py`)
   - Координирует несколько fetcher'ов с fallback
   - Поддерживает приоритизацию источников per-exchange

2. **DefaultWSFetcher** (`src/data/fetchers.py`)
   - WebSocket fetcher с динамическим масштабированием семафора
   - Пер-символьные таймауты, retries, exponential backoff
   - Конфигурируется через `ExchangeConfig`

3. **DefaultRESTFetcher** (`src/data/fetchers.py`)
   - REST fetcher через CCXT batch API
   - Fallback при отсутствии WS

4. **Orchestrator** (`src/core/orchestrator.py`)
   - Координирует цикл: fetch → pipeline → signal-engine → output
   - Поддерживает асинхронный scheduler (APScheduler)

5. **SignalEngine** (`src/core/signal_engine.py`)
   - Генерирует арбитражные сигналы (carry-trade pairs)
   - Фильтрует по ликвидности и комиссиям

### Процесс

```
Fetch (FallbackAdapter)
  ↓
Pipeline (validate → normalize → calculate_metrics)
  ↓
SignalEngine (generate_signals)
  ↓
Output (CSV, Telegram, Email)
```

## Тесты

Всего 46 тестов (unit + integration):
```bash
# Unit тесты
python -m pytest tests/unit -q

# Integration тесты
python -m pytest tests/integration -q

# Все тесты
python -m pytest tests/ -q
```

Ключевые тесты:
- `test_fallback_adapter_applies_ws_dynamic_config`: проверяет применение параметров из config
- `test_concurrency_limit`: проверяет соблюдение лимита параллелизма
- `test_retries_and_backoff`: проверяет retry-логику
- `test_timeout_leads_to_datasource_error`: проверяет handling таймаутов

## Что дальше (масштабирование)

1. **Список бирж (15 целевых)**
   - Расширить config/exchanges.yaml с 15 биржами
   - Добавить symbol-discovery скрипт

2. **WS Connection Pooling**
   - Переиспользовать соединения per-exchange и per-stream
   - Снизить overhead на открытие соединений

3. **Фильтры и метрики**
   - Open Interest, Volume, Liquidity Score
   - Исторические ставки и статистика

4. **Production-ready**
   - Мониторинг (Prometheus metrics)
   - Persistent store (SQLite/Postgres)
   - CI/CD и Docker deployment
   - Secure credential handling

## Локальная разработка

```bash
# Установка зависимостей
pip install -r requirements.txt

# Запуск тестов
pytest tests/ -q

# Запуск одного цикла с логами
PYTHONUNBUFFERED=1 python main.py --run-once --log-level DEBUG
```
