"""Telegram-only dispatch for full signal lists (no log noise)."""

from __future__ import annotations

from typing import Any

from src.data.models import ArbitrageSignal
from src.output.alerts_config import AlertsConfig
from src.output.signal_dispatcher import (
    _build_telegram_notifier,
    _telegram_channel_enabled,
)
from src.output.validator import pre_output_validation
from src.utils.config_manager import AppConfig


async def dispatch_telegram_signals(
    signals: list[ArbitrageSignal],
    config: AppConfig,
    alerts: AlertsConfig,
) -> dict[str, Any]:
    """Send full signal list to Telegram only (not logged to app logs)."""
    result: dict[str, Any] = {"telegram_sent": 0, "skipped_validation": False}
    if not signals:
        return result
    if not pre_output_validation(signals):
        result["skipped_validation"] = True
        return result
    if not _telegram_channel_enabled(config, alerts):
        return result
    notifier = _build_telegram_notifier(config, alerts)
    if not notifier.is_configured():
        return result
    await notifier.send_signals(signals)
    result["telegram_sent"] = len(signals)
    return result
