"""Telegram notifications for arbitrage signals."""

from __future__ import annotations

import logging
import os
from urllib.parse import quote

from src.data.models import ArbitrageSignal

logger = logging.getLogger(__name__)

COINGLASS_BASE = "https://www.coinglass.com/tv/ru/"


def _coinglass_url(symbol: str) -> str:
    """Build Coinglass link from unified symbol (e.g. BTC/USDT)."""
    token = symbol.split("/")[0].upper()
    return f"{COINGLASS_BASE}{quote(token)}"


def format_signal_message(signal: ArbitrageSignal) -> str:
    """Format a single signal for Telegram."""
    long_status = signal.source_status.get(signal.leg_long_exchange, "unknown")
    short_status = signal.source_status.get(signal.leg_short_exchange, "unknown")
    url = _coinglass_url(signal.symbol)
    return (
        f"📊 *{signal.symbol}* Funding Arbitrage\n"
        f"🟢 Long: `{signal.leg_long_exchange}` ({signal.funding_rate_long:.4%}) [{long_status}]\n"
        f"🔴 Short: `{signal.leg_short_exchange}` ({signal.funding_rate_short:.4%}) [{short_status}]\n"
        f"💰 PNL: *{signal.net_profit:.0f} USDT*\n"
        f"📈 ROI: *{signal.pnl_pct:.3f}%*\n"
        f"💧 Liquidity: {signal.liquidity_score:.2f}\n"
        f"🔗 [Coinglass]({url})"
    )


def format_batch_message(signals: list[ArbitrageSignal]) -> str:
    """Format multiple signals into one Telegram message."""
    header = f"🚀 *Funding Arbitrage Signals* ({len(signals)})\n\n"
    body = "\n\n---\n\n".join(format_signal_message(s) for s in signals)
    return header + body


class TelegramNotifier:
    """Send signal alerts via Telegram Bot API."""

    def __init__(
        self,
        bot_token: str | None = None,
        chat_id: str | None = None,
        max_signals_per_message: int = 5,
    ) -> None:
        self.bot_token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID", "")
        self.max_signals_per_message = max_signals_per_message

    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    async def send_signals(self, signals: list[ArbitrageSignal]) -> None:
        """Send signals to Telegram in batches."""
        if not signals:
            return
        if not self.is_configured():
            logger.warning("telegram_notifier: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing")
            return

        from telegram import Bot

        bot = Bot(token=self.bot_token)
        for i in range(0, len(signals), self.max_signals_per_message):
            batch = signals[i : i + self.max_signals_per_message]
            text = format_batch_message(batch)
            await bot.send_message(
                chat_id=self.chat_id,
                text=text,
                parse_mode="Markdown",
                disable_web_page_preview=False,
            )