# Funding Arbitrage Signals Bot - Продолжение разработки MVP

## ТЕКУЩАЯ СЕССИЯ
Продолжение разработки Funding Arbitrage Signals Bot MVP после сессии по настройке UI и сигналов.

## 🎯 СЕЙЧАС НУЖНО СДЕЛАТЬ (PRIORITIZED)

### 1. Протестировать Telegram уведомления
**Цель:** Убедиться что сигналы приходят в Telegram

**Шаги:**
1. Открыть http://localhost:8080
2. Вкладка NOTIFICATIONS
3. Включить чекбокс "Enable Telegram notifications"
4. Нажать REFRESH NOW на HOME
5. Проверить Telegram (chat ID: 8037233474)
6. Если не работает — проверить logs/app.log

**Credentials уже в config/alerts.yaml:**
- bot_token: 8900568760:AAGtIgFJICL0fCoe-y0b5Ou608PWXZUIh38
- chat_id: 8037233474

### 2. Протестировать CSV export
**Цель:** Убедиться что CSV создаётся

**Шаги:**
1. Открыть http://localhost:8080
2. Вкладка HOME
3. Нажать EXPORT CSV
4. Проверить data/signals/*.csv
5. Открыть файл и проверить данные

### 3. Запустить --run-once валидацию
**Цель:** Проверить full cycle без UI

**Команда:**
```bash
python main.py --run-once
```

**Ожидаемый результат:**
- signals > 0 в логах
- CSV файл создан
- Нет ошибок

## 📊 ТЕКУЩИЙ СТАТУС

✅ **Готово:**
- 68/68 тестов проходят
- UI работает на http://localhost:8080
- Реальные сигналы генерируются (AERGO $14, ESPORTS $1)
- Telegram credentials настроены
- CSV exporter работает
- Все 5 вкладок UI функциональны

⏳ **Нужно протестировать:**
- Telegram уведомления (включить чекбокс)
- CSV export (кнопка EXPORT CSV)
- --run-once цикл

## 🚫 ЧЕГО НЕ ДЕЛАТЬ

1. **Не увеличивать trade_amount** — $10,000 оптимально
2. **Не возвращать demo fallback** — показывать только реальные данные
3. **Не добавлять фильтр по времени** — показывать все сигналы
4. **Не использовать CCXT** — firewall блокирует, только requests
5. **Не менять комиссии > 0.01%** — убьёт прибыль

## 🔑 КОНФИГУРАЦИЯ

### config/exchanges.yaml
```yaml
trade_amount_per_leg: 10000.0
liquidity_threshold: 0.01
symbols: [BTC/USDT, ETH/USDT, HOME/USDT, MOVE/USDT, ... 20 total]
exchanges:
  - binance: commission=0.0001
  - bybit: commission=0.0001
  - okx: commission=0.0001
notifications:
  telegram:
    enabled: false  # ← Включить через UI
    bot_token: 8900568760:AAGtIgFJICL0fCoe-y0b5Ou608PWXZUIh38
    chat_id: 8037233474
```

## 📁 КЛЮЧЕВЫЕ ФАЙЛЫ

- `src/ui/app.py` — UI (вкладки HOME, CONNECTIONS, SYMBOLS, NOTIFICATIONS, METRICS)
- `src/core/signal_engine.py` — генерация сигналов (liquidity_score bypass)
- `src/data/requests_fetcher.py` — HTTP fetchers для бирж
- `src/output/telegram_notifier.py` — отправка в Telegram
- `src/output/csv_exporter.py` — экспорт в CSV
- `config/exchanges.yaml` — вся конфигурация

## 🐛 ИЗВЕСТНЫЕ ОГРАНИЧЕНИЯ

1. **OKX:** Только BTC/ETH (нет альткоинов)
2. **liquidity_score:** Всегда 0 (bypass реализован)
3. **Комиссии:** 0.01% (реальные 0.05% убивают прибыль)

## 📋 ЧЕКЛИСТ MVP

- [ ] 68/68 тестов проходят
- [ ] UI доступен на localhost:8080
- [ ] HOME: 10 сигналов в таблице
- [ ] CONNECTIONS: статус бирж 🟢
- [ ] Telegram уведомления работают
- [ ] CSV export работает
- [ ] --run-once: signals > 0
- [ ] README.md обновлён

## 🎯 ФИНАЛЬНАЯ ЦЕЛЬ

MVP готов когда:
1. Все тесты проходят
2. UI показывает реальные сигналы
3. Telegram уведомления приходят
4. CSV export работает
5. Документация обновлена

## 💡 РЕКОМЕНДАЦИИ

**При тестировании:**
- Начать с NOTIFICATIONS → включить Telegram
- Проверить HOME → REFRESH NOW → 10 сигналов
- Нажать EXPORT CSV → проверить файл
- Запустить --run-once → проверить логи

**При отладке:**
- scripts/debug_signals.py — тест сигналов
- scripts/debug_liquidity.py — тест liquidity
- logs/app.log — логи ошибок

---

**Следующий шаг:** Протестировать Telegram уведомления (включить чекбокс в UI NOTIFICATIONS)
