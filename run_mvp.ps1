# Запуск MVP Funding Arbitrage Signals Bot
# PowerShell скрипт для Windows

Write-Host "🚀 Запуск MVP..." -ForegroundColor Green

# Убедимся что находимся в корне проекта
if (-not (Test-Path "main.py")) {
    Write-Host "❌ Ошибка: Запустите из корня проекта" -ForegroundColor Red
    exit 1
}

# Проверим что Python установлен
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "❌ Python не установлен" -ForegroundColor Red
    exit 1
}

Write-Host "✓ Окружение готово" -ForegroundColor Green
Write-Host ""
Write-Host "📋 Опции запуска:" -ForegroundColor Cyan
Write-Host "  1. main.py                 - WebUI на http://localhost:8080"
Write-Host "  2. main.py --run-once      - Один цикл fetch -> signals"
Write-Host "  3. pytest tests/ -q        - Запустить все тесты"
Write-Host "  4. pytest tests/integration/test_arbitrage_demo.py -v -s  - Тест arbitrage"
Write-Host ""

# Запуск с подробным логированием
$env:PYTHONUNBUFFERED = 1
Write-Host "▶️  Запускаю: python main.py" -ForegroundColor Yellow
Write-Host ""

python main.py

Write-Host ""
Write-Host "✅ MVP завершен" -ForegroundColor Green
