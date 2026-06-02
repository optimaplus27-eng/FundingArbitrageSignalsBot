#!/bin/bash
# Запуск MVP Funding Arbitrage Signals Bot

echo "🚀 Запуск MVP..."

# Убедимся что находимся в корне проекта
if [ ! -f "main.py" ]; then
    echo "❌ Ошибка: Запустите из корня проекта"
    exit 1
fi

# Запуск с подробным логированием
export PYTHONUNBUFFERED=1
python main.py --log-level=debug
