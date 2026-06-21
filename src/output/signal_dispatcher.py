"""Dispatch signal alerts via Telegram and Email."""

from __future__ import annotations

import logging
import os
from typing import Any

from src.data.models import ArbitrageSignal
from src.output.alerts_config import AlertsConfig
from src.output.email_notifier import EmailNotifier
from src.output.telegram_notifier import TelegramNotifier
from src.output.validator import pre_output_validation
from src.utils.config_manager import AppConfig

logger = logging.getLogger(__name__)


def _telegram_channel_enabled(config: AppConfig, alerts: AlertsConfig) -> bool:
    if not alerts.telegram_enabled:
        return False
    notifications = getattr(config, "notifications", None) or {}
    tg = notifications.get("telegram", {})
    if not tg.get("enabled", True):
        return False
    notify_types = tg.get("notify_types", {})
    return notify_types.get("signals", True)


def _email_channel_enabled(config: AppConfig, alerts: AlertsConfig) -> bool:
    if not alerts.email_enabled:
        return False
    notifications = getattr(config, "notifications", None) or {}
    em = notifications.get("email", {})
    return bool(em.get("enabled", False))


def _build_telegram_notifier(
    config: AppConfig, alerts: AlertsConfig
) -> TelegramNotifier:
    tg = (getattr(config, "notifications", None) or {}).get("telegram", {})
    return TelegramNotifier(
        bot_token=tg.get("bot_token", ""),
        chat_id=str(tg.get("chat_id", "")),
        max_signals_per_message=alerts.telegram_max_per_message,
    )


def _build_email_notifier(config: AppConfig, alerts: AlertsConfig) -> EmailNotifier:
    em = (getattr(config, "notifications", None) or {}).get("email", {})
    return EmailNotifier(
        host=em.get("smtp_server") or os.getenv("SMTP_HOST", ""),
        port=em.get("smtp_port") or os.getenv("SMTP_PORT", "587"),
        user=em.get("sender_email") or os.getenv("SMTP_USER", ""),
        password=em.get("sender_password") or os.getenv("SMTP_PASS", ""),
        subject_prefix=em.get("subject_prefix", alerts.email_subject_prefix),
    )


async def dispatch_signal_alerts(
    signals: list[ArbitrageSignal],
    config: AppConfig,
    alerts: AlertsConfig,
) -> dict[str, Any]:
    """Send filtered signals via Telegram/Email when configured."""
    result: dict[str, Any] = {
        "telegram_sent": 0,
        "email_sent": False,
        "skipped_validation": False,
    }
    if not signals:
        return result

    if not pre_output_validation(signals):
        logger.warning("dispatch_signal_alerts: validation failed", extra={"count": len(signals)})
        result["skipped_validation"] = True
        return result

    if _telegram_channel_enabled(config, alerts):
        notifier = _build_telegram_notifier(config, alerts)
        if notifier.is_configured():
            await notifier.send_signals(signals)
            result["telegram_sent"] = len(signals)

    if _email_channel_enabled(config, alerts):
        email = _build_email_notifier(config, alerts)
        em_cfg = (getattr(config, "notifications", None) or {}).get("email", {})
        recipients = (
            [em_cfg["recipient_email"]] if em_cfg.get("recipient_email") else None
        )
        if email.is_configured():
            await email.send_signals(signals, recipients=recipients)
            result["email_sent"] = True

    return result
