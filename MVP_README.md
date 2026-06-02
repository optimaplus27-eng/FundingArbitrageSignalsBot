# Funding Arbitrage Signals Bot - MVP

**Статус**: ✅ Production Ready (для 3 бирж)

## Что Это

Бот для поиска арбитражных возможностей между funding rates на разных криптовалютных биржах.

## Быстрый Старт

### 1. Установка

```bash
pip install -e .
```

### 2. Запуск Демо (без интернета)

```bash
python scripts/run_mvp_demo.py
```

**Ожидаемый результат:**
```
>>> SIGNAL #1: BTC/USDT
    Long  on bybit      @ FR=0.000050 (0.0050%)
    Short on binance    @ FR=0.000200 (0.0200%)
    Spread:     0.0150% per cycle
    Net Profit: $2.00 per $20,000 capital
    ROI:        1.00%
```

### 3. Запуск с реальными биржами

```bash
# Единый цикл
python main.py --run-once

# Web UI (рекомендуется)
python main.py
# Откройте http://localhost:8080
```

## Тесты

```bash
# Все тесты (63 шт)
python -m pytest tests/ -q

# Unit тесты (55 шт)
python -m pytest tests/unit -q

# Integration тесты (8 шт)
python -m pytest tests/integration -q
```

## Архитектура

```
┌─────────────────┐
│  FallbackAdapter│  ← REST → WebSocket → Web (автоматический fallback)
└────────┬────────┘
         ↓
┌─────────────────┐
│   Pipeline      │  ← Validation → Normalization → Metrics
└────────┬────────┘
         ↓
┌─────────────────┐
│ SignalEngine    │  ← Pairwise comparison + ROI calculation
└────────┬────────┘
         ↓
┌─────────────────┐
│   Output        │  ← CSV + Telegram + Email
└─────────────────┘
```

## Поддерживаемые Биржи

- ✅ Binance (REST + WebSocket)
- ✅ Bybit (REST + WebSocket)
- ✅ OKX (REST + WebSocket)

## Конфигурация

Файл `config/exchanges.yaml` содержит:
- Список бирж и их параметры
- Комиссии trading fees
- Настройки WebSocket (concurrency, timeout, retries)
- Список символов для мониторинга

## Результат

Сигналы сохраняются в `data/signals/` в формате CSV с деталями:
- Символ (BTC/USDT, ETH/USDT, и т.д.)
- Длинная нога (биржа с lower funding rate)
- Короткая нога (биржа с higher funding rate)
- Спред и net profit
- ROI и liquidity score

## Следующие Шаги

1. **Настроить Telegram уведомления**: добавьте токены в `.env`
2. **Добавить символы**: через Web UI или редактируя `config/exchanges.yaml`
3. **Масштабирование**: см. `ROADMAP.md` (Phase 1-4 для 15+ бирж)

## Документация

- `QUICKSTART.md` — Подробные инструкции
- `MVP_STATUS.md` — Статус реализации
- `ROADMAP.md` — План развития
- `DEPLOYMENT.md` — Инструкции по деплою
