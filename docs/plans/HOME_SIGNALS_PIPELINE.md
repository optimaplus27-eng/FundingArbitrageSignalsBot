# План: Home Signals Pipeline

## Цель

Home: сигналы по всем монетам из SYMBOLS на доступных биржах, фильтр по funding time и PNL, CSV, Telegram/Email.

## Шаги

| # | Шаг | Статус |
|---|-----|--------|
| 2.1 | Вынести фильтрацию/сортировку в `src/core/signal_filters.py` | ✅ |
| 2.2 | `generate_all_symbol_signals()` — 1 сигнал на символ без global top_n | ✅ |
| 2.3 | Home: generate all → filter → sort → display top_n | ✅ |
| 2.4 | CSV через `CsvExporter` после refresh/cycle | ✅ |
| 2.5 | Telegram/Email для отфильтрованного списка | ✅ |
| 2.6 | Orchestrator: общий pipeline с Home | ✅ |
| 2.7 | Интеграционные тесты | ✅ |
| 2.8 | Версия `1.4.0-MVP` | ✅ |
| 2.9 | Commit + push | pending |

## Принцип

- `top_n` — только лимит таблицы UI
- CSV и уведомления — все отфильтрованные сигналы

## Тесты

- `tests/unit/test_signal_filters.py` — фильтры и сортировка ✅
- `tests/unit/test_signal_engine_all_symbols.py` — generate_all ✅
- `tests/unit/test_home_signal_pipeline.py` — pipeline order ✅
- `tests/integration/test_home_full_cycle.py` — полный цикл ✅
