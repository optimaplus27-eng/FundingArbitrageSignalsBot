"""Email notifications for arbitrage signals."""

from __future__ import annotations

import logging
import os
from email.message import EmailMessage

from src.data.models import ArbitrageSignal
from src.output.telegram_notifier import format_batch_message

logger = logging.getLogger(__name__)


class EmailNotifier:
    """Send signal alerts via SMTP (aiosmtplib)."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        user: str | None = None,
        password: str | None = None,
        subject_prefix: str = "[Funding Arbitrage]",
    ) -> None:
        self.host = host or os.getenv("SMTP_HOST", "")
        self.port = int(port or os.getenv("SMTP_PORT", "587"))
        self.user = user or os.getenv("SMTP_USER", "")
        self.password = password or os.getenv("SMTP_PASS", "")
        self.subject_prefix = subject_prefix

    def is_configured(self) -> bool:
        return bool(self.host and self.user and self.password)

    async def send_signals(
        self,
        signals: list[ArbitrageSignal],
        recipients: list[str] | None = None,
    ) -> None:
        """Send HTML/plain email with signal summary."""
        if not signals:
            return
        if not self.is_configured():
            logger.warning("email_notifier: SMTP credentials not configured")
            return

        import aiosmtplib

        to_addrs = recipients or [self.user]
        body = format_batch_message(signals).replace("*", "")
        msg = EmailMessage()
        msg["From"] = self.user
        msg["To"] = ", ".join(to_addrs)
        msg["Subject"] = f"{self.subject_prefix} {len(signals)} signal(s)"
        msg.set_content(body)

        await aiosmtplib.send(
            msg,
            hostname=self.host,
            port=self.port,
            username=self.user,
            password=self.password,
            start_tls=True,
        )