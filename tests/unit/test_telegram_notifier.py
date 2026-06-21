"""Tests for Telegram notifier with log support."""

import asyncio
from datetime import datetime, timezone, timedelta

import pytest

from src.data.models import ArbitrageSignal
from src.output.telegram_notifier import TelegramNotifier, format_signal_message, format_batch_message


class TestTelegramNotifier:
    """Test Telegram notifier functionality."""

    def test_notifier_not_configured(self):
        """Test notifier without configuration."""
        notifier = TelegramNotifier(bot_token=None, chat_id=None)
        assert notifier.is_configured() is False

    def test_notifier_configured(self):
        """Test notifier with configuration."""
        notifier = TelegramNotifier(
            bot_token="123456:ABCdefGHIjklMNOpqrsTUVwxyz",
            chat_id="123456789",
        )
        assert notifier.is_configured() is True

    def test_notifier_max_signals_default(self):
        """Test default max signals per message."""
        notifier = TelegramNotifier(
            bot_token="123456:ABCdefGHIjklMNOpqrsTUVwxyz",
            chat_id="123456789",
        )
        assert notifier.max_signals_per_message == 5

    def test_notifier_max_signals_custom(self):
        """Test custom max signals per message."""
        notifier = TelegramNotifier(
            bot_token="123456:ABCdefGHIjklMNOpqrsTUVwxyz",
            chat_id="123456789",
            max_signals_per_message=10,
        )
        assert notifier.max_signals_per_message == 10

    @pytest.mark.asyncio
    async def test_send_log_message_not_configured(self):
        """Test send_log_message without configuration."""
        notifier = TelegramNotifier()
        result = await notifier.send_log_message("Test message", "INFO", "INFO")
        assert result is False

    @pytest.mark.asyncio
    async def test_send_batched_logs_not_configured(self):
        """Test send_batched_logs without configuration."""
        notifier = TelegramNotifier()
        
        logs = [
            {"level": "INFO", "category": "test", "message": "Test 1"},
            {"level": "ERROR", "category": "test", "message": "Test 2"},
        ]
        result = await notifier.send_batched_logs(logs)
        assert result == 0

    @pytest.mark.asyncio
    async def test_send_batched_logs_with_filters(self):
        """Test send_batched_logs with category filters."""
        notifier = TelegramNotifier(
            bot_token="123456:ABCdefGHIjklMNOpqrsTUVwxyz",
            chat_id="123456789",
        )
        
        # Create mock logs
        logs = [
            {"level": "INFO", "category": "connections", "message": "Connected"},
            {"level": "ERROR", "category": "coinglass", "message": "Parse failed"},
            {"level": "WARNING", "category": "signals", "message": "Low liquidity"},
        ]
        
        # Filter to only send errors
        filters = {
            "ERROR": True,
            "WARNING": False,
            "INFO": False,
            "connections": False,
            "coinglass": True,
            "signals": False,
        }
        
        result = await notifier.send_batched_logs(logs, filters)
        # Should attempt to send (will fail without real bot, but returns count)
        assert isinstance(result, int)

    @pytest.mark.asyncio
    async def test_test_connection_not_configured(self):
        """Test test_connection without configuration."""
        notifier = TelegramNotifier()
        result = await notifier.test_connection()
        assert result is False


class TestTelegramSignalFormatting:
    """Test signal message formatting."""

    def test_format_signal_message(self):
        """Test single signal formatting."""
        now = datetime.now(timezone.utc)
        signal = ArbitrageSignal(
            symbol="BTC/USDT",
            leg_long_exchange="binance",
            leg_short_exchange="bybit",
            funding_rate_long=0.0001,
            funding_rate_short=0.00005,
            spread_fund=0.00005,
            net_profit=5.0,
            pnl_pct=0.05,
            capital=10000,
            total_commissions=0.5,
            liquidity_score=0.8,
            source_status={
                "binance": "active",
                "bybit": "active",
            },
            funding_interval_minutes=480,
            next_funding_long_time=now + timedelta(hours=7),
            next_funding_short_time=now + timedelta(hours=7),
        )
        
        message = format_signal_message(signal)
        
        assert "BTC/USDT" in message
        assert "binance" in message
        assert "bybit" in message
        assert "5 USDT" in message
        assert "0.050%" in message
        assert "Coinglass" in message
        assert "funding in" in message.lower()

    def test_format_batch_message(self):
        """Test batch signal formatting."""
        now = datetime.now(timezone.utc)
        signals = [
            ArbitrageSignal(
                symbol="BTC/USDT",
                leg_long_exchange="binance",
                leg_short_exchange="bybit",
                funding_rate_long=0.0001,
                funding_rate_short=0.00005,
                spread_fund=0.00005,
                net_profit=5.0,
                pnl_pct=0.05,
                capital=10000,
                total_commissions=0.5,
                liquidity_score=0.8,
                source_status={},
                funding_interval_minutes=480,
                next_funding_long_time=now + timedelta(hours=7),
                next_funding_short_time=now + timedelta(hours=7),
            ),
            ArbitrageSignal(
                symbol="ETH/USDT",
                leg_long_exchange="binance",
                leg_short_exchange="okx",
                funding_rate_long=0.00008,
                funding_rate_short=0.00003,
                spread_fund=0.00005,
                net_profit=3.0,
                pnl_pct=0.03,
                capital=10000,
                total_commissions=0.4,
                liquidity_score=0.7,
                source_status={},
                funding_interval_minutes=480,
                next_funding_long_time=now + timedelta(hours=7),
                next_funding_short_time=now + timedelta(hours=7),
            ),
        ]
        
        message = format_batch_message(signals)
        
        assert "2" in message  # Count
        assert "BTC/USDT" in message
        assert "ETH/USDT" in message
        assert "---" in message  # Separator
