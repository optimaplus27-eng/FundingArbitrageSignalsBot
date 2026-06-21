"""Tests for Telegram-only full signal dispatch."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from src.data.models import ArbitrageSignal
from src.output.alerts_config import AlertsConfig
from src.output.telegram_signal_dispatch import dispatch_telegram_signals
from src.utils.config_manager import AppConfig


def _signal() -> ArbitrageSignal:
    now = datetime.now(timezone.utc)
    return ArbitrageSignal(
        symbol="BTC/USDT",
        leg_long_exchange="binance",
        leg_short_exchange="bybit",
        funding_rate_long=0.0001,
        funding_rate_short=0.0005,
        spread_fund=0.0004,
        net_profit=42.0,
        pnl_pct=0.21,
        capital=20000.0,
        total_commissions=0.0,
        liquidity_score=1.0,
        source_status={},
        next_funding_long_time=now,
        next_funding_short_time=now,
    )


@pytest.mark.asyncio
async def test_dispatch_telegram_full_list_without_email() -> None:
    cfg = AppConfig(
        notifications={
            "telegram": {
                "enabled": True,
                "bot_token": "123456:ABCdefGHIjklMNOpqrsTUVwxyz",
                "chat_id": "123456789",
                "notify_types": {"signals": True},
            },
            "email": {"enabled": True},
        }
    )
    signals = [_signal(), _signal()]
    signals[1] = signals[1].model_copy(update={"symbol": "ETH/USDT"})

    with patch(
        "src.output.signal_dispatcher.TelegramNotifier.send_signals",
        new_callable=AsyncMock,
    ) as mock_tg:
        with patch(
            "src.output.telegram_signal_dispatch.pre_output_validation",
            return_value=True,
        ):
            result = await dispatch_telegram_signals(
                signals, cfg, AlertsConfig(telegram_enabled=True, email_enabled=True)
            )

    assert result["telegram_sent"] == 2
    mock_tg.assert_awaited_once_with(signals)
