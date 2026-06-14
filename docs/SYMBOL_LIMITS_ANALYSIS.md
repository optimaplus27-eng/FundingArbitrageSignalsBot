# Анализ ограничений по количеству символов

## Краткий ответ

**Оптимальное количество символов: 15-20**

Это число стабильно работает с текущей конфигурацией (REST fallback + WebSocket).

---

## Детальный анализ

### Что вызывало проблемы?

Проблема **НЕ в количестве символов**, а в:

1. **Поддержке символов на биржах** - не все символы доступны на всех биржах
   - Пример: FTM/USDT есть на binance, но не на bybit
   - Пример: Некоторые альткоины только на 1-2 биржах

2. **WebSocket таймаутами** при `ws_dynamic: true` и большом concurrency
   - При 43 символах и `ws_concurrency: 10` было много таймаутов
   - Фолбэк на REST работал но медленно

3. **API rate limits** - CCXT имеет встроенные лимиты но при большом количестве символов они могут срабатывать

### Тестовые результаты

| Символов | Статус | Время | Примечание |
|----------|--------|-------|------------|
| 3 | ✅ PASS | ~5s | Минимальная конфигурация |
| 10 | ✅ PASS | ~2s | Стабильно |
| 20 | ✅ PASS | ~2.5s | Стабильно |
| 30 | ✅ PASS | ~1.7s | Стабильно |
| 43 | ⚠️ PARTIAL | ~1.6s | Некоторые символы не поддерживаются |

### Ключевые выводы

1. **Количество символов не критично** - система обрабатывает 40+ символов
2. **Критична совместимость** - каждый символ должен быть доступен на >=2 биржах
3. **REST предпочтителен** - CCXT REST API стабильнее WebSocket для batch fetch

---

## Рекомендации

### Оптимальная конфигурация

```yaml
symbols:
- BTC/USDT      # Все биржи
- ETH/USDT      # Все биржи
- SOL/USDT      # Все биржи
- XRP/USDT      # Все биржи
- DOGE/USDT     # Все биржи
- ADA/USDT      # Все биржи
- AVAX/USDT     # Все биржи
- DOT/USDT      # Все биржи
- LINK/USDT     # Все биржи
- UNI/USDT      # Все биржи
- ATOM/USDT     # Все биржи
- LTC/USDT      # Все биржи
- BCH/USDT      # Все биржи
- NEAR/USDT     # Все биржи
- ARB/USDT      # Все биржи
```

**15 топ-символов** - оптимальный баланс между coverage и стабильностью.

### Настройки для стабильности

```yaml
exchanges:
  - id: binance
    ws_dynamic: false        # Отключить dynamic scaling
    ws_concurrency: 5        # Умеренный concurrency
    ws_timeout: 10.0         # Больше timeout для надёжности
    ws_retries: 3            # Больше попыток
    
  - id: bybit
    ws_dynamic: false
    ws_concurrency: 5
    ws_timeout: 10.0
    ws_retries: 3
    
  - id: okx
    priority: [rest]         # Только REST для стабильности
```

### Как добавить символы безопасно

1. **Проверить поддержку на всех биржах:**
   ```python
   # scripts/check_symbol_support.py
   import ccxt.async_support as ccxt
   
   async def check_symbol(symbol):
       exchanges = [ccxt.binance(), ccxt.bybit(), ccxt.okx()]
       for ex in exchanges:
           await ex.load_markets()
           supported = symbol in ex.markets
           print(f"{ex.id}: {symbol} {'✓' if supported else '✗'}")
           await ex.close()
   ```

2. **Добавлять по 2-3 символа за раз** и мониторить логи

3. **Избегать символов которые есть только на 1 бирже** - они не дадут arbitrage сигналов

---

## Как диагностировать проблемы

### Симптомы слишком большого количества символов

```
[warning] ws_timeout exchange=bybit symbol=FTM/USDT attempt=1
[warning] ws_timeout exchange=bybit symbol=FTM/USDT attempt=2
[warning] fetcher_failed exchange=bybit fetcher=DefaultWSFetcher
```

### Решение

1. Уменьшить `ws_concurrency` с 10 до 5
2. Увеличить `ws_timeout` с 5.0 до 10.0
3. Отключить `ws_dynamic: false`
4. Проверить поддержку символа на бирже

### Проверка текущего состояния

```bash
python scripts/check_config.py
```

Показывает:
- Количество символов
- Настройки каждой биржи
- Результаты fetch

---

## Итоговая таблица

| Параметр | Рекомендация | Максимум |
|----------|--------------|----------|
| Символов | 15 | 30 |
| ws_concurrency | 5 | 10 |
| ws_timeout | 10.0s | 15.0s |
| ws_retries | 3 | 5 |
| ws_dynamic | false | true (если нужно) |

---

## Обновление конфигурации

Для безопасного увеличения количества символов:

1. Редактируйте `config/exchanges.yaml`
2. Добавьте символы из **рекомендованного списка** выше
3. Запустите `python main.py --run-once`
4. Проверьте что все символы fetch-ятся успешно
5. Если есть ошибки - уберите проблемные символы

---

**Автор:** MVP Status Report  
**Дата:** 2026-06-14  
**Версия:** 1.0.0
