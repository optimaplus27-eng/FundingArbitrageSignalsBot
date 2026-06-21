# 🚀 Quick Setup Guide

## ⚠️ КРИТИЧЕСКИ ВАЖНО: Безопасность API ключей

**Ваши текущие ключи скомпрометированы** (были в git history). Необходимо:

1. **Удалить старые ключи** на всех биржах
2. **Создать новые ключи** с ограничениями
3. **Никогда не коммитьте** `.env` в git

---

## 📝 Шаг 1: Создайте новые API ключи

### Binance
1. Зайдите на https://www.binance.com/en/my/settings/api-management
2. Удалите старые ключи
3. Создайте новый ключ:
   - ✅ Enable **Futures Trading**
   - ❌ **НЕ** enable Withdraw
   - ✅ Добавьте IP whitelist (рекомендуется)
4. Сохраните **API Key** и **Secret Key**

### Bybit
1. Зайдите на https://www.bybit.com/settings/api-management
2. Создайте новый ключ:
   - ✅ Permissions: **Futures/Derivatives**
   - ❌ **НЕ** включайте Withdraw
   - ✅ API Key type: **Custom**

### OKX
1. Зайдите на https://www.okx.com/account/my-api
2. Создайте новый ключ:
   - ✅ API name: `funding-bot`
   - ✅ Permissions: **Read-only + Trade**
   - ❌ **НЕ** включайте Withdraw
   - 📝 Запомните **Passphrase** (понадобится)

### BitGet
1. Зайдите на https://www.bitget.com/account/newapi
2. Создайте новый ключ:
   - ✅ API Type: **Futures**
   - ✅ Permissions: **Read + Trade**
   - ❌ **НЕ** включайте Withdraw
   - 📝 Запомните **Passphrase** (понадобится)

---

## 🔐 Шаг 2: Заполните .env файл

Откройте `.env` и замените placeholder'ы на ваши **новые** ключи:

```bash
# Binance
BINANCE_API_KEY=ваш_новый_ключ_binance
BINANCE_API_SECRET=ваш_новый_secret_binance

# Bybit
BYBIT_API_KEY=ваш_новый_ключ_bybit
BYBIT_API_SECRET=ваш_новый_secret_bybit

# OKX
OKX_API_KEY=ваш_новый_ключ_okx
OKX_API_SECRET=ваш_новый_secret_okx
OKX_API_PASSPHRASE=ваш_passphrase_okx

# BitGet
BITGET_API_KEY=ваш_новый_ключ_bitget
BITGET_API_SECRET=ваш_новый_secret_bitget
BITGET_API_PASSPHRASE=ваш_passphrase_bitget
```

---

## 📱 Шаг 3: Настройте Telegram (опционально)

### 1. Создайте бота
1. Откройте Telegram
2. Найдите **@BotFather**
3. Отправьте `/newbot`
4. Введите имя бота (например: `FundingArbitrageBot`)
5. Введите username бота (должен заканчиваться на `bot`, например: `funding_arbitrage_bot`)
6. **Сохраните токен** (выглядит как: `1234567890:ABCdefGHIjklMNOpqrsTUVwxyz`)

### 2. Узнайте свой Chat ID
1. Найдите **@userinfobot** в Telegram
2. Нажмите **Start**
3. Бот покажет ваш **Id** (например: `123456789`)

### 3. Добавьте бота в .env
```bash
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_CHAT_ID=123456789
```

### 4. Запустите бота
1. Найдите своего бота в Telegram
2. Нажмите **Start**

---

## ✅ Шаг 4: Проверка конфигурации

```bash
# Проверка безопасности
python scripts/security_check.py

# Ожидаемый результат:
# [OK] Config file is secure
# [OK] .env file exists and appears configured
# [OK] No sensitive files tracked by git
```

---

## 🎯 Шаг 5: Запуск

### CLI режим (один цикл)
```bash
python main.py --run-once
```

### UI режим (веб-интерфейс)
```bash
python main.py --ui
```
Откройте http://localhost:8080 в браузере

---

## 🧪 Шаг 6: Проверка работы

### Проверка CSV
```bash
# PowerShell
Get-Content data\signals\current.csv -Head 10

# Должны быть строки с сигналами
```

### Проверка Telegram
1. Откройте UI: http://localhost:8080
2. Перейдите на вкладку **Notifications**
3. Нажмите **📧 Send Test Message**
4. Проверьте Telegram

---

## 🔧 Troubleshooting

### Ошибка: "Invalid API key"
- ✅ Проверьте, что ключи новые (после ротации)
- ✅ Проверьте права доступа (Futures Trading)
- ✅ Проверьте, что нет лишних пробелов в .env

### Ошибка: "WebSocket timeout"
- ✅ Это нормально без API ключей
- ✅ С ключами должно работать

### Ошибка: "Telegram bot not found"
- ✅ Проверьте токен бота
- ✅ Убедитесь, что нажали Start в боте
- ✅ Проверьте chat_id

---

## 📁 Структура файлов

```
.env                        # ← Заполните сами (секреты)
config/exchanges.yaml       # ← Placeholders only (безопасно)
config/exchanges.example.yaml  # ← Шаблон для справки
```

---

## 🆘 Need Help?

1. Проверьте логи: `logs/`
2. Запустите с debug: `python main.py --run-once --debug`
3. Проверьте тесты: `pytest tests/ -v`
