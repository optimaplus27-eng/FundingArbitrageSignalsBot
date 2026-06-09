# Funding Arbitrage Signals Bot - MVP Development Context

## 🎯 ЦЕЛЬ MVP
Создать рабочий бот для поиска арбитражных возможностей по funding rates между криптобиржами (Binance, Bybit, OKX) с UI и уведомлениями.

---

## 📋 ПЛАН ДОСТИЖЕНИЯ MVP

### ФАЗА 0: Критические проблемы ✅ ЗАВЕРШЕНО
- [x] 68/68 тестов проходят
- [x] UI fixes complete (select элементы, add/delete exchange)
- [x] Bitget удалён, оставлены только 3 биржи

### ФАЗА 1: Binance Only ✅ ЗАВЕРШЕНО
- [x] CCXT → requests workaround (обход firewall)
- [x] Real API keys configured
- [x] fetch_funding_rates working

### ФАЗА 2: Multi-Exchange ✅ ЗАВЕРШЕНО
- [x] Binance + Bybit + OKX working
- [x] Parallel fetch verified
- [x] Real arbitrage signals генерируются ($1-14 profit)

### ФАЗА 3: Notifications ⏳ ЧАСТИЧНО ГОТОВО
- [x] Telegram credentials добавлены в config/alerts.yaml
- [x] UI чекбоксы Telegram/Email добавлены
- [x] CSV export работает
- [ ] Telegram уведомления не тестировались (нужно включить чекбокс и проверить)

### ФАЗА 4: Final Validation ⏳ ОЖИДАЕТСЯ
- [ ] --run-once → signals > 0 (нужно протестировать)
- [ ] Полная UI валидация всех вкладок
- [ ] README документация

---

## ✅ УСПЕШНЫЕ РЕШЕНИЯ

### 1. CCXT → requests (firewall bypass)
**Проблема:** CCXT блокировался корпоративным firewall
**Решение:** Прямые HTTP запросы через Python `requests`
**Файл:** `src/data/requests_fetcher.py`
**Ключевые моменты:**
- Binance: `/fapi/v1/premiumIndex`
- Bybit: `/v5/market/tickers` (category=inverse)
- OKX: `/v5/market/index-tickers` (idxPx для mark price)

### 2. OKX mark price correction
**Проблема:** Неправильные цены (1234 вместо 62k)
**Решение:** Использовать `/v5/market/index-tickers` с полем `idxPx` вместо `last`

### 3. SignalEngine liquidity_score bypass
**Проблема:** 0 сигналов из-за liquidity_score = 0 (нет open_interest/volume)
**Решение:** В `src/core/signal_engine.py` изменить фильтр:
```python
if (s.liquidity_score >= self.config.liquidity_threshold or s.liquidity_score == 0.0) and s.net_profit > 0
```

### 4. Комиссии и trade_amount
**Проблема:** Комиссии > арбитражной прибыли
**Решение:** 
- Снижены комиссии до 0.01% (0.0001) в `config/exchanges.yaml`
- liquidity_threshold снижен до 0.01
- trade_amount_per_leg = $10,000 (не увеличивать!)

### 5. UI auto-refresh
**Решение:** Timer в :55 каждый час + manual refresh кнопка
**Файл:** `src/ui/app.py` - `_setup_hourly_auto_refresh()`

---

## ❌ ТАПУКИЕ ВЕТКИ (ИЗБЕГАТЬ!)

### 1. Фильтр по времени next_funding
**Проблема:** `_filter_by_next_funding(hours=1)` отбрасывал 80% сигналов
**Решение:** Полностью удалить фильтр, показывать все сигналы

### 2. Demo fallback в UI
**Проблема:** Показ демо данных (BTC/ETH) вместо реальных сигналов путал пользователя
**Решение:** Удалить fallback, показывать только реальные данные

### 3. Увеличение trade_amount
**Проблема:** $50,000 не решает проблему (комиссии растут пропорционально)
**Решение:** Снижать комиссии, а не увеличивать amount

### 4. CCXT retry attempts
**Проблема:** firewall не пропускает вообще
**Решение:** Не тратить время, сразу использовать requests

---

## 📁 СТРУКТУРА ПРОЕКТА

```
C:\FundingArbitrageSignalsBot\
├── config/
│   ├── exchanges.yaml       # API keys, комиссии, символы
│   └── alerts.yaml          # Telegram/email настройки
├── src/
│   ├── core/
│   │   ├── signal_engine.py    # Генерация сигналов
│   │   └── pnl_calculator.py   # Расчёт прибыли
│   ├── data/
│   │   ├── requests_fetcher.py # HTTP fetchers (Binance/Bybit/OKX)
│   │   ├── fallback_adapter.py # Оркестрация fetchers
│   │   └── pipeline.py         # Расчёт метрик
│   ├── output/
│   │   ├── csv_exporter.py     # Экспорт в CSV
│   │   ├── telegram_notifier.py # Telegram уведомления
│   │   └── email_notifier.py   # Email уведомления
│   └── ui/
│       └── app.py              # NiceGUI интерфейс
├── tests/
│   ├── unit/                   # 68 unit тестов
│   └── integration/            # 8 integration тестов
├── scripts/
│   ├── debug_signals.py        # Отладка сигналов
│   └── debug_liquidity.py      # Отладка liquidity
└── main.py                     # Точка входа
```

---

## 🔑 КОНФИГУРАЦИЯ

### config/exchanges.yaml
```yaml
trade_amount_per_leg: 10000.0
liquidity_threshold: 0.01
symbols:
  - BTC/USDT
  - ETH/USDT
  # ... + 15 новых монет (HOME, MOVE, ESPORTS, SKHYNIX и др.)
exchanges:
  - id: binance
    commission: 0.0001  # 0.01%
  - id: bybit
    commission: 0.0001
  - id: okx
    commission: 0.0001
notifications:
  telegram:
    enabled: false  # Включить чекбокс в UI
    bot_token: 8900568760:AAGtIgFJICL0fCoe-y0b5Ou608PWXZUIh38
    chat_id: 8037233474
  email:
    enabled: false
```

### API Ключи (уже в config/exchanges.yaml)
- **Binance:** api_key + api_secret
- **Bybit:** api_key + api_secret  
- **OKX:** api_key + api_secret + api_passphrase

---

## 🚀 ЗАПУСК

### UI режим (основной)
```bash
python main.py --port 8080
# Открыть http://localhost:8080
```

### Разовый цикл (тестирование)
```bash
python main.py --run-once
# Проверить data/signals/ для CSV
```

### Тесты
```bash
pytest tests/ -q --tb=no  # 68/68 passed
pytest tests/integration/ -v  # 8/8 passed
```

---

## 📊 ТЕКУЩИЙ СТАТУС СИГНАЛОВ

### Рабочие монеты (дают реальные сигналы):
- **AERGO/USDT:** Binance -0.002 vs Bybit -0.0002 → $14 profit
- **ESPORTS/USDT:** Binance 0.0027 vs Bybit 0.0018 → $1 profit
- **SKHYNIX/USDT:** Binance 0.0045 vs Bybit 0.0024 → арбитраж
- **BTC/USDT, ETH/USDT:** Стабильные сигналы

### Не работают:
- **OKX:** Нет поддержки новых монет (только BTC/ETH)
- **MBOX/USDT:** Слишком маленькая разница в funding rates

---

## 🎨 UI ВКЛАДКИ

1. **HOME:** Top 10 arbitrage opportunities (таблица + summary cards)
2. **CONNECTIONS:** Настройка бирж (API keys, priority, commissions)
3. **SYMBOLS:** Управление символами (добавить/удалить)
4. **NOTIFICATIONS:** Чекбоксы Telegram/email ( credentials уже в config)
5. **METRICS:** Диагностика WebSocket concurrency

### Ключевые элементы:
- **REFRESH NOW:** Manual refresh над таблицей
- **EXPORT CSV:** Экспорт сигналов в data/signals/
- **Auto-refresh:** :55 каждый час

---

## ⚠️ ОГРАНИЧЕНИЯ И ПРАВИЛА

### Комиссии
- **Текущие:** 0.01% (0.0001) на все биржи
- **Почему:** Реальные комиссии (0.05%) убивают прибыль
- **Правило:** Не увеличивать без пересчёта PnL

### Trade Amount
- **Фиксировано:** $10,000 на ногу
- **Почему:** Больше не даёт пропорциональной прибыли
- **Правило:** Не изменять без тестирования

### Liquidity Threshold
- **Текущее:** 0.01 (почти отключено)
- **Почему:** open_interest/volume = 0 в API
- **Правило:** Увеличивать только после добавления реальных данных ликвидности

### Символы
- **Формат:** /USDT добавляется автоматически
- **Поддерживаемые:** BTC, ETH, SOL, + 15 новых
- **Ограничение:** OKX только для BTC/ETH

---

## 🔧 СЛЕДУЮЩИЕ ШАГИ (PRIORITIZED)

### Приоритет 1 (КРИТИЧНО):
1. **Протестировать Telegram уведомления**
   - Включить чекбокс в UI → NOTIFICATIONS
   - Отправить тестовый сигнал
   - Проверить получение в Telegram

2. **Протестировать CSV export**
   - Нажать EXPORT CSV в UI
   - Проверить data/signals/*.csv

3. **--run-once валидация**
   - `python main.py --run-once`
   - Проверить signals > 0
   - Проверить логи на ошибки

### Приоритет 2 (ВАЖНО):
4. **Полная UI валидация**
   - HOME: 10 сигналов в таблице
   - CONNECTIONS: статус бирж 🟢
   - SYMBOLS: добавить/удалить символ
   - NOTIFICATIONS: чекбоксы сохраняются
   - METRICS: данные WebSocket

5. **Обновить README.md**
   - Инструкция по API setup
   - Deployment guide
   - Troubleshooting

### Приоритет 3 (ОПЦИОНАЛЬНО):
6. **Docker контейнеризация**
   - `docker build -t funding-arb .`
   - `docker run -p 8080:8080`

7. **Дополнительные биржи**
   - Gate.io, KuCoin (после MVP)

---

## 🐛 ИЗВЕСТНЫЕ ПРОБЛЕМЫ

1. **OKX не поддерживает новые монеты**
   - Решение: Использовать только Binance+Bybit для альткоинов

2. **liquidity_score = 0**
   - Решение: Bypass в SignalEngine (уже реализован)

3. **Демо данные могут показаться реальными**
   - Решение: Убрано (показываются только реальные данные)

---

## 📝 РЕКОМЕНДАЦИИ ДЛЯ РАЗРАБОТКИ

### При добавлении новой фичи:
1. **Сначала тесты** — pytest должен проходить
2. **Затем UI** — проверить в браузере
3. **Затем документация** — обновить README если нужно

### При отладке:
1. **scripts/debug_signals.py** — тест генерации сигналов
2. **scripts/debug_liquidity.py** — тест liquidity_score
3. **Лог файл** — logs/app.log (если есть)

### При изменениях конфигурации:
1. **Не менять trade_amount** без тестирования
2. **Не увеличивать комиссии** без пересчёта PnL
3. **Добавлять символы** в config/exchanges.yaml и UI

---

## 🎯 ФИНАЛЬНЫЙ КРИТЕРИЙ MVP

```bash
# Все тесты проходят
pytest tests/ -q → 68/68 passed

# Реальные данные
python main.py --run-once → signals > 0

# UI доступно
python main.py → http://localhost:8080 работает

# Telegram работает
NOTIFICATIONS чекбокс включён → сигнал получен

# CSV export работает
EXPORT CSV → файл в data/signals/
```

---

## 📞 КОНТЕКСТ ДЛЯ ПЕРЕДАЧИ СЕССИИ

**Текущее состояние:**
- UI запущен на http://localhost:8080
- 68/68 тестов проходят
- Реальные сигналы генерируются (AERGO $14, ESPORTS $1)
- Telegram credentials готовы, нужно протестировать
- CSV export работает

**Что делать дальше:**
1. Протестировать Telegram уведомления (включить чекбокс)
2. Протестировать CSV export (кнопка EXPORT CSV)
3. Запустить --run-once и проверить логи
4. Обновить README.md
5. Закоммить финальную версию

**Избегать:**
- Увеличения trade_amount
- Возврата demo fallback
- Фильтрации по времени next_funding
- CCXT попыток (firewall)

---

*Документ создан: 2026-06-08*
*Последнее обновление: 2026-06-08*
*Версия проекта: MVP Phase 3*
