# 📜 ПРАВИЛА РАЗРАБОТКИ

## 🗣️ ЯЗЫК ОБЩЕНИЯ

- Весь диалог с пользователем, пояснения, комментарии в ответах ассистента и документация для человека — **только на русском языке**.
- Исключение: идентификаторы в коде, имена API, логи и сообщения библиотек могут оставаться на английском, если так принято в экосистеме.

## 💰 ФОРМУЛА PNL & ROI (STRICT)

1. `volume = amount / mark_price` (для каждой биржи)
2. Ноги: `leg_long` = биржа с меньшим `funding_rate`, `leg_short` = с большим
3. `fundingLong_pnl = -(vol_long * price_long * rate_long)`
4. `fundingShort_pnl = (vol_short * price_short * rate_short)`
5. `totalCommissions = (price_long*vol_long*fee_long + price_short*vol_short*fee_short) * 2`
6. `netProfit = round(fundingLong_pnl + fundingShort_pnl - totalCommissions)`
7. `capital = amount * 2`
8. `pnl_pct = (netProfit / capital) * 100` — КЛАССИЧЕСКИЙ ROI
9. Параметр `amount` берётся из UI-настройки `trade_amount_per_leg` (default: 10000.0)

## 🔄 ПАЙПЛАЙН ДАННЫХ

- Сырые данные → `Pydantic` валидация (очистка NaN, диапазоны rates ∈ [-1.0, 1.0], price > 0)
- Группировка → `pandas` merge по `symbol` + унификация форматов (BTCUSDT → BTC/USDT)
- Метрики → `numpy/pandas`: Liquidity Score (OI/Volume), Stability Index (variance 24h), Avg Spread

## 🔌 FALLBACK ИСТОЧНИКОВ

- Строгая последовательность: `REST (ccxt)` → `WebSocket`
- Web Scraper / Playwright fallback больше не поддерживается в этой версии
- При сбое: лог `WARN`, переход к следующему, обновление UI-статуса 🟢/🟡/🔴
- При полном сбое биржи — исключение из текущего цикла сравнения

## ✅ ПРЕД-ВЫХОДНАЯ ВАЛИДАЦИЯ

Перед экспортом в CSV/Telegram:

1. Сериализация `ArbitrageSignal` без исключений
2. `netProfit > 0` и `pnl_pct > 0`
3. Нет дубликатов `symbol` в топ-10
4. `spread_fund != 0`

## 🖥️ UI & КОНФИГ

- `trade_amount_per_leg`: float, >0, default=10000.0
- `commission` на биржу: float ∈ [0.0, 0.01]
- Индикаторы: 🟢 (активен), 🟡 (фолбэк успешен), 🔴 (все источники недоступны)
- Изменения сохраняются в `config/exchanges.yaml` с валидацией
- **API ключи**: для Binance/Bybit — 2 поля (key, secret), для OKX/BitGet — 3 поля (key, secret, passphrase)

## 🔑 API КЛЮЧИ БИРЖ

| Биржа | Поля | Примечание |
|-------|------|------------|
| Binance | `api_key`, `api_secret` | Public/Private режим |
| Bybit | `api_key`, `api_secret` | Public/Private режим |
| OKX | `api_key`, `api_secret`, `api_passphrase` | **Обязателен пароль** |
| BitGet | `api_key`, `api_secret`, `api_passphrase` | **Обязателен пароль** |
| Остальные | `api_key`, `api_secret` | Public/Private режим |

## 🔌 ПОДКЛЮЧЕНИЕ НОВОЙ БИРЖИ

**Единый реестр:** `src/data/exchange_registry.py` — все подключённые биржи (`SUPPORTED_EXCHANGES`), WS-список и биржи с passphrase (`PASSPHRASE_EXCHANGES`).

**Таймауты:** `src/data/connection_utils.py` → `fetch_timeout_seconds(ex)` — всегда из `ex.ws_timeout`. **Не** добавлять `if exchange == "bitget"` в UI.

При добавлении биржи в проект **обязательно**:

0. **Реестр** (`exchange_registry.py`): добавить id в `SUPPORTED_EXCHANGES` (и при необходимости в `PASSPHRASE_EXCHANGES`).
1. **REST** (`src/data/requests_fetcher.py`): `_fetch_[id]()`, парсинг `nextFundingTime`, fallback через `resolve_next_funding_time()`.
2. **WebSocket** (`src/data/ws_fetcher.py`): `_fetch_[id]()`, регистрация в `handlers`, сборка строки через `_build_ws_row()` — **всегда** с `next_funding_time`.
3. **UI** (`src/ui/app.py`): dropdown «Add Exchange» — `sorted(SUPPORTED_EXCHANGES)`; health/test/reconnect — `fetch_timeout_seconds(ex)`.
4. **Тесты** (`tests/unit/test_exchange_parity.py` + per-exchange):
   - REST unit-тест (respx), WS unit-тест с `next_funding_time is not None`
   - health-check для новой биржи в `test_health_check.py`
   - parity: REST/WS handler для каждого id из реестра
5. **Скрипт:** `scripts/test_api_fetch.py` — тест для каждой биржи (желательно из config).
6. **Документация**: обновить `RULES.md`, `docs/ADD_NEW_EXCHANGE_PROMPT.md`.

Текущие биржи: см. `SUPPORTED_EXCHANGES` в `exchange_registry.py` (сейчас: `binance`, `bybit`, `okx`, `bitget`).

## 🚀 MVP ПРАВИЛА (FASE 0-4)

### ФАЗА 0: Исправление критических проблем
- Все тесты должны проходить 
- Исправить UI Connections (select элементы заполняются корректно)

### ФАЗА 1: Реальные данные (Binance Only)
- API ключи в config/exchanges.yaml (key + secret)
- DefaultRESTFetcher работает с реальными данными Binance
- `python main.py --run-once` → реальные сигналы (не демо)

### ФАЗА 2: Multi-Exchange 
- API ключи всех бирж в config
- Параллельный fetch 3 бирж
- Arbitrage сигналы между всеми парами

### ФАЗА 3: Уведомления (опционально)
- Telegram notifier (чекбокс включения/выключения)
- Email notifier (чекбокс включения/выключения)
- CSV экспорт в data/signals/

### ФАЗА 4: Финальная валидация
- Полный тестовый прогон 
- UI все вкладки работают
- End-to-end цикл с реальными данными
- Обновлённая документация

## 🧪 ТЕСТЫ & QA

- Все изменения должны сопровождаться тестами
- Перед commit: `pytest tests/ -q` → 0 failed
- Интеграционные тесты: `pytest tests/integration/ -v`
- Не коммитить секреты (API ключи, .env)

## 🎨 СТИЛЬ & ТИПИЗАЦИЯ

- `mypy --strict`, `ruff`, `black`
- Обязательные аннотации типов для всех публичных функций
- Google-style docstrings
- Блокирующий код запрещён в `async`-контексте
- Все объяснения, цели и инструкции от ассистента должны выводиться на русском языке

## 🔒 GIT & GITHUB

- При создании репозитория на GitHub **всегда выбирать visibility: Private**.
- Рабочий цикл изменений — строго **add → commit → push** (без пропуска шагов):
  1. `git add` — только релевантные файлы (не коммитить `.env`, секреты, `__pycache__`, `.pytest_cache`).
  2. ``git commit`` — осмысленное сообщение на русском или английском (что и зачем изменилось).
  3. `git push` — отправка в remote после успешного commit.
- Перед push убедиться, что тесты и `scripts/validate_rules.py --ci-mode` проходят.
- Не использовать `git push --force` на `main`/`master` без явного запроса.
