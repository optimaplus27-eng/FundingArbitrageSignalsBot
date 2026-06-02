Что можно улучшить дальше (вне базового плана)
WebSocket / Playwright fetchers (сейчас заглушки)
Мульти-символьный fetch (не только BTC/USDT)
Расширение интеграционных тестов с реальными ccxt-моками
Напишите, что делать дальше: «инициализируй git» (после установки Git), «запусти бота» или «доработай WebSocket».
Web Scraper (Playwright)

+Рефакторинг: продолжить BaseFetcher/fallback и убрать старые заглушки Playwright.
+Фича: вернуть/реализовать web-scraper или улучшить DefaultWSFetcher (параллелизм).
Док: обновить README и CODE_RULES.md в коде/CI.

+Добавить конфигирование этих параметров через ExchangeConfig или через DI в FallbackAdapter.
+Написать нагрузочные/интеграционные тесты для DefaultWSFetcher.
+Реализовать фичу для динамического масштабирования семафора по нагрузке.
+Прописать эти параметры в exchanges.yaml и добавить пример в README.md.
Добавить интеграционные тесты для пер-эксчендж WS-параметров.
Обновить exchanges.yaml в доке с полными примерами для всех бирж.
Добавить validation/limits в ExchangeConfig (если хочешь более строгие диапазоны).
Добавил timing/benchmark harness для реального нагрузочного теста (много символов, замеры скорости)?
Или добавить CI-партию, запускающую integration tests?
+Включить автоскейлинг по умолчанию и добавить параметры в ExchangeConfig/exchanges.yaml (например ws_dynamic, ws_max_concurrency, ws_scale_*).
Подготовить диагностический вывод / метрики (peak concurrency, scale events) для логов или UI.
+добавить ws_dynamic/ws_max_concurrency непосредственно в exchanges.yaml генерацию