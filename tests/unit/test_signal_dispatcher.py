"""Tests for signal alert dispatcher."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from src.data.models import ArbitrageSignal
from src.output.alerts_config import AlertsConfig
from src.output.signal_dispatcher import dispatch_signal_alerts
from src.utils.config_manager import AppConfig


def _signal(symbol: str = "BTC/USDT") -> ArbitrageSignal:
    return ArbitrageSignal(
        symbol=symbol,
        leg_long_exchange="binance",
        leg_short_exchange="bybit",
        funding_rate_long=0.0001,
        funding_rate_short=0.0005,
        spread_fund=0.0004,
        net_profit=42.0,
        pnl_pct=0.21,
        capital=20000.0,
        total_commissions=8.0,
        liquidity_score=1.2,
        source_status={},
        created_at=datetime(2026, 5, 31, tzinfo=timezone.utc),
    )


@pytest.mark.asyncio
async def test_dispatch_sends_telegram_for_filtered_signals() -> None:
    cfg = AppConfig(
        notifications={
            "telegram": {
                "enabled": True,
                "bot_token": "123456:ABCdefGHIjklMNOpqrsTUVwxyz",
                "chat_id": "123456789",
                "notify_types": {"signals": True},
            }
        }
    )
    alerts = AlertsConfig(telegram_enabled=True, telegram_max_per_message=5)
    signals = [_signal("BTC/USDT"), _signal("ETH/USDT")]

    with patch(
        "src.output.signal_dispatcher.TelegramNotifier.send_signals",
        new_callable=AsyncMock,
    ) as mock_send:
        result = await dispatch_signal_alerts(signals, cfg, alerts)

    assert result["telegram_sent"] == 2
    mock_send.assert_awaited_once_with(signals)


@pytest.mark.asyncio
async def test_dispatch_skips_when_notify_signals_disabled() -> None:
    cfg = AppConfig(
        notifications={
            "telegram": {
                "enabled": True,
                "bot_token": "123456:ABCdefGHIjklMNOpqrsTUVwxyz",
                "chat_id": "123456789",
                "notify_types": {"signals": False},
            }
        }
    )
    alerts = AlertsConfig(telegram_enabled=True)

    with patch(
        "src.output.signal_dispatcher.TelegramNotifier.send_signals",
        new_callable=AsyncMock,
    ) as mock_send:
        result = await dispatch_signal_alerts([_signal()], cfg, alerts)

    assert result["telegram_sent"] == 0
    mock_send.assert_not_awaited()


@pytest.mark.asyncio
async def test_dispatch_empty_signals() -> None:
    result = await dispatch_signal_alerts([], AppConfig(), AlertsConfig())
    assert result["telegram_sent"] == 0
    assert result["email_sent"] is False
