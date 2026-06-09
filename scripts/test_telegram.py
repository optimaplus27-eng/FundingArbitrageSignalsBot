#!/usr/bin/env python3
"""Test Telegram notifications."""

import asyncio
import sys
import os
from pathlib import Path

# Set UTF-8 encoding for Windows
os.environ['PYTHONIOENCODING'] = 'utf-8'

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.output.telegram_notifier import TelegramNotifier, format_signal_message
from src.data.models import ArbitrageSignal
from datetime import datetime, timedelta, timezone


async def test_telegram():
    """Test sending a signal to Telegram."""
    # Config from exchanges.yaml
    bot_token = "8900568760:AAGtIgFJICL0fCoe-y0b5Ou608PWXZUIh38"
    chat_id = "8037233474"
    
    notifier = TelegramNotifier(bot_token=bot_token, chat_id=chat_id)
    
    if not notifier.is_configured():
        print("Telegram not configured (missing bot_token or chat_id)")
        return
    
    print("OK: Telegram configured")
    
    # Create a test signal
    now = datetime.now(timezone.utc)
    test_signal = ArbitrageSignal(
        symbol="BTC/USDT",
        leg_long_exchange="bybit",
        leg_short_exchange="binance",
        funding_rate_long=0.0001,
        funding_rate_short=-0.0002,
        spread_fund=0.0003,
        net_profit=30.0,
        pnl_pct=0.15,
        capital=20000.0,
        total_commissions=4.0,
        liquidity_score=0.85,
        source_status={"bybit": "active", "binance": "active"},
        funding_interval_minutes=480,
        next_funding_long_time=now + timedelta(hours=7, minutes=50),
        next_funding_short_time=now + timedelta(hours=7, minutes=55),
    )
    
    # Test message formatting
    message = format_signal_message(test_signal)
    print("\nTest message:")
    print(message)
    
    # Send test signal
    print("\nSending test signal to Telegram...")
    try:
        await notifier.send_signals([test_signal])
        print("OK: Test signal sent successfully!")
        print(f"Check Telegram chat: {chat_id}")
    except Exception as e:
        print(f"Failed to send signal: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_telegram())
