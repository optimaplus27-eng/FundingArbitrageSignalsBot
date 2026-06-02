# Запуск MVP в Production

## Быстрый старт

### Шаг 1: Установка зависимостей

```bash
pip install ccxt websockets pydantic pandas structlog apscheduler pyyaml nicegui
```

### Шаг 2: Конфигурация символов

Отредактируйте `config/exchanges.yaml` и добавьте нужные символы:

```yaml
symbols:
  - BTC/USDT
  - ETH/USDT
  - SOL/USDT
  
exchanges:
  - id: binance
    name: Binance
    enabled: true
    priority: [rest, websocket]
    ws_dynamic: true
    ws_concurrency: 10
```

### Шаг 3: Запуск UI

```bash
python main.py
```

Web-интерфейс откроется на `http://localhost:8080`

## UI Функции

### Вкладка Settings
- ✅ Сумма на сделку (trade_amount_per_leg) — капитал для одной ноги
- ✅ Включение/отключение бирж
- ✅ Комиссии per-exchange
- ✅ Статус подключения (🟢 REST, 🟡 WebSocket, 🔴 Down)

### Вкладка Symbols
- ✅ Просмотр текущих символов (в формате `BTC/USDT`)
- ✅ Добавление новых: вводите только тикер (`BTC`, `ETH`, `SOL`) — `/USDT` добавляется автоматически
- ✅ Удаление символов
- ✅ Автосохранение в config/exchanges.yaml

## Запуск без UI (CLI)

### Один цикл
```bash
python main.py --run-once
```

### Фоновый процесс с логами
```bash
python main.py --log-file logs/signals.log
```

## Тестирование Arbitrage Сценария

```bash
# Запуск test с мок-данными (не требует интернета)
pytest tests/integration/test_arbitrage_demo.py -v -s

# Результат: 2 прибыльных arbitrage сигнала найдены
```

## Файлы конфигурации

| Файл | Назначение |
|------|-----------|
| `config/exchanges.yaml` | Биржи, символы, WebSocket параметры |
| `config/alerts.yaml` | Email/Telegram уведомления |
| `logs/` | Log файлы |
| `data/signals/*.csv` | Сохранённые сигналы |

## Мониторинг

- **Логи**: `logs/signals.log` (структурированные JSON)
- **Сигналы**: `data/signals/signals_YYYYMMDD_HHMMSS.csv`
- **UI Индикаторы**: 
  - 🟢 REST API доступен
  - 🟡 WebSocket подключен
  - 🔴 Биржа недоступна

## Troubleshooting

### Ошибка: "No module named 'src'"
```bash
# Убедитесь что работаете из корня проекта
cd C:\FundingArbitrageSignalsBot
python main.py
```

### Ошибка: "WebSocket timeout"
- Увеличьте `ws_timeout` в config/exchanges.yaml
- Проверьте интернет-соединение
- Уменьшите `ws_concurrency` если система перегружена

### Ошибка: "API rate limit"
- Уменьшите количество символов
- Увеличьте интервал между запросами (в Orchestrator)
- Используйте REST вместо WebSocket для менее критичных данных

## Развёртывание на Production

1. **Docker**
   ```bash
   docker build -t funding-signals .
   docker run -p 8080:8080 -v ./config:/app/config funding-signals
   ```

2. **Kubernetes** (если есть K8s кластер)
   - См. `ROADMAP.md` фаза 4

3. **Systemd** (Linux)
   - Создайте `/etc/systemd/system/funding-signals.service`
   - `systemctl start funding-signals`

## Что работает сейчас

✅ 3 биржи (binance, bybit, okx)  
✅ 3+ символа (BTC/USDT, ETH/USDT, SOL/USDT)  
✅ Arбитраж сигналы (с ROI расчётом)  
✅ WebSocket с автоскейлингом  
✅ Fallback chain (REST → WS → Web)  
✅ Email/Telegram уведомления  
✅ Web UI (NiceGUI)  

## Следующие шаги

**Фаза 1** (2-3 дня): 15 бирж  
**Фаза 2** (2-3 дня): Auto-discover 1000+ символов  
**Фаза 3** (3-5 дней): WebSocket pooling  
**Фаза 4** (4-7 дней): Production K8s  

---

Детально: см. [ROADMAP.md](ROADMAP.md) и [QUICKSTART.md](QUICKSTART.md)
