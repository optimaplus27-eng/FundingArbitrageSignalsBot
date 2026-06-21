# 📱 Настройка Telegram уведомлений

## ❌ Текущая ошибка

```
telegram.error.BadRequest: Chat not found
```

Это означает, что бот не может найти ваш chat_id.

---

## ✅ Пошаговое исправление

### Шаг 1: Проверьте, что вы нажали START в боте

1. Откройте Telegram
2. Найдите вашего бота (по имени, которое вы создали в @BotFather)
3. **Нажмите кнопку "Start"** или отправьте `/start`

**Без этого бот не может отправлять вам сообщения!**

---

### Шаг 2: Проверьте chat_id

#### Вариант A: Используйте @userinfobot

1. Найдите **@userinfobot** в Telegram
2. Нажмите **Start**
3. Скопируйте ваш **Id** (число, например: `123456789`)

#### Вариант B: Используйте @getmyid_bot

1. Найдите **@getmyid_bot** в Telegram
2. Нажмите **Start**
3. Скопируйте **Your User ID**

---

### Шаг 3: Обновите .env

Откройте `.env` и проверьте:

```bash
# Правильный формат:
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_CHAT_ID=123456789
```

**Частые ошибки:**
- ❌ Chat ID содержит буквы (должно быть число)
- ❌ Chat ID с символом `@` (только число)
- ❌ Лишние пробелы до/после значения
- ❌ Не нажали Start в боте

---

### Шаг 4: Проверка работы

#### Тест через UI:

1. Откройте http://localhost:8080
2. Перейдите на вкладку **Notifications**
3. Нажмите **📧 Send Test Message**
4. Проверьте Telegram

#### Тест через Python:

```bash
python -c "import os; from dotenv import load_dotenv; load_dotenv(); print('Token:', os.getenv('TELEGRAM_BOT_TOKEN')[:20] + '...'); print('Chat ID:', os.getenv('TELEGRAM_CHAT_ID'))"
```

---

## 🔍 Как узнать chat_id через браузер

Если у вас уже есть бот:

1. Откройте в браузере:
   ```
   https://api.telegram.org/bot<ВАШ_ТОКЕН>/getUpdates
   ```
   Пример:
   ```
   https://api.telegram.org/bot1234567890:ABCdefGHIjklMNOpqrsTUVwxyz/getUpdates
   ```

2. Нажмите **Start** в боте (в Telegram)

3. Обновите страницу в браузере

4. Найдите в ответе `"chat":{"id":123456789,...}` — это ваш chat_id

---

## ✅ Проверка после настройки

Запустите:

```bash
python main.py --run-once
```

В конце должно быть:

```
[info] cycle_complete signals=X
[info] telegram_sent count=X
```

**Вместо ошибки "Chat not found"**

---

## 🆘 Всё ещё не работает?

### Проверьте токен бота

```bash
python -c "import requests; token='ВАШ_ТОКЕН'; r=requests.get(f'https://api.telegram.org/bot{token}/getMe'); print(r.json())"
```

Должно вернуть:
```json
{"ok": true, "result": {"id": 123456789, "is_bot": true, "first_name": "..."}}
```

### Проверьте chat_id

Убедитесь, что chat_id — это **число**, а не строка:

```bash
# Правильно:
TELEGRAM_CHAT_ID=123456789

# Неправильно:
TELEGRAM_CHAT_ID=@username
TELEGRAM_CHAT_ID=123456789abc
TELEGRAM_CHAT_ID="123456789"
```

---

## 📝 Пример готового .env

```bash
# Binance
BINANCE_API_KEY=pQr5StUvWxYz1234567890AbCdEfGhIjKlMn
BINANCE_API_SECRET=OpQrStUvWxYz1234567890AbCdEfGhIjKlMnOpQr

# Bybit
BYBIT_API_KEY=AbCdEfGhIjKlMn
BYBIT_API_SECRET=OpQrStUvWxYz1234567890AbCdEfGhIjKlMn

# OKX
OKX_API_KEY=12345678-abcd-1234-abcd-123456789012
OKX_API_SECRET=ABCDEF1234567890ABCDEF1234567890
OKX_API_PASSPHRASE=MyPassphrase123

# BitGet
BITGET_API_KEY=bg_1234567890abcdef
BITGET_API_SECRET=abcdef1234567890abcdef1234567890
BITGET_API_PASSPHRASE=MyPassphrase456

# Telegram
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_CHAT_ID=987654321

# Settings
FUNDING_BOT_DEMO_MODE=false
FUNDING_BOT_COINGLASS_AUTO=true
```
