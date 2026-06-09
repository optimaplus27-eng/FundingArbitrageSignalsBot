"""Telegram notification test script - sync version."""

from __future__ import annotations

import yaml
import requests
from pathlib import Path


def test_telegram() -> None:
    """Test Telegram notification configuration."""
    # Load configuration
    config_path = Path("config/exchanges.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    telegram_config = config.get("notifications", {}).get("telegram", {})

    if not telegram_config.get("enabled"):
        print("Telegram notifications are disabled in config")
        return

    bot_token = telegram_config.get("bot_token")
    chat_id = telegram_config.get("chat_id")

    if not bot_token or not chat_id:
        print("Missing bot_token or chat_id in config")
        return

    print("OK: Telegram configured")
    print(f"Bot token: {bot_token[:20]}...")
    print(f"Chat ID: {chat_id}")

    # Send test message
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": "Test message from Funding Arbitrage Signals Bot\n\nBot is working! [OK]",
    }

    response = requests.post(url, json=payload, timeout=10)
    
    if response.status_code == 200:
        result = response.json()
        if result.get("ok"):
            print("SUCCESS: Test message sent!")
            return

    print(f"FAILED: {response.status_code} - {response.text}")


if __name__ == "__main__":
    test_telegram()
