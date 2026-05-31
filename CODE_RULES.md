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
