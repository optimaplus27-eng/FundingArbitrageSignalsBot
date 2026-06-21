"""Telegram notifications for arbitrage signals."""

from __future__ import annotations

import logging
import os
from urllib.parse import quote

from src.data.funding_time import format_time_to_funding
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
    long_in = format_time_to_funding(signal.next_funding_long_time)
    short_in = format_time_to_funding(signal.next_funding_short_time)
    return (
        f"📊 *{signal.symbol}* Funding Arbitrage\n"
        f"🟢 Long: `{signal.leg_long_exchange}` ({signal.funding_rate_long:.4%}) [{long_status}]\n"
        f"⏱ Long funding in: *{long_in}*\n"
        f"🔴 Short: `{signal.leg_short_exchange}` ({signal.funding_rate_short:.4%}) [{short_status}]\n"
        f"⏱ Short funding in: *{short_in}*\n"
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
        self.bot_token = bot_token or ""  # Only use explicit token, never fall back to env
        self.chat_id = chat_id or ""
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

    async def send_log_message(
        self,
        message: str,
        category: str = "INFO",
        level: str = "INFO",
    ) -> bool:
        """Send a log message to Telegram.
        
        Args:
            message: Log message content
            category: Log category (connections, parsing, coinglass, signals)
            level: Log level (INFO, WARNING, ERROR)
        
        Returns:
            True if message was sent successfully
        """
        if not self.is_configured():
            return False
        
        try:
            from telegram import Bot
            
            # Add emoji based on level and category
            emoji_map = {
                "ERROR": "❌",
                "WARNING": "⚠️",
                "INFO": "ℹ️",
            }
            category_emoji_map = {
                "connections": "🔌",
                "parsing": "🔄",
                "coinglass": "🔍",
                "signals": "📊",
            }
            
            level_emoji = emoji_map.get(level, "📝")
            category_emoji = category_emoji_map.get(category, "")
            
            formatted_message = f"{level_emoji} {category_emoji} *{category.upper()} [{level}]*\n{message}"
            
            bot = Bot(token=self.bot_token)
            await bot.send_message(
                chat_id=self.chat_id,
                text=formatted_message,
                parse_mode="Markdown",
            )
            logger.debug(f"Telegram log sent: {category}/{level}")
            return True
        except Exception as e:
            logger.error(f"Telegram log send failed: {e}")
            return False

    async def send_batched_logs(
        self,
        logs: list[dict[str, str]],
        filters: dict[str, bool] | None = None,
    ) -> int:
        """Send batched log messages to Telegram with filters.
        
        Args:
            logs: List of log entries with 'level', 'category', 'message' keys
            filters: Dict of category -> bool to filter which logs to send
        
        Returns:
            Number of log messages sent
        """
        if not self.is_configured() or not logs:
            logger.warning(f"send_batched_logs skipped: configured={self.is_configured()}, logs_count={len(logs)}")
            return 0
        
        # Default filters - send all if None
        if filters is None:
            filters = {
                "ERROR": True,
                "WARNING": True,
                "connections": True,
                "coinglass": True,
                "signals": True,
            }
        
        logger.info(f"send_batched_logs: processing {len(logs)} logs with filters={filters}")
        
        sent_count = 0
        # Group logs by category
        grouped_logs: dict[str, list[str]] = {}
        
        for log in logs:
            category = log.get("category", "INFO")
            level = log.get("level", "INFO")
            message = log.get("message", "")
            
            # Apply filters - check level first, then category
            should_send = False
            if level == "ERROR" and filters.get("ERROR"):
                should_send = True
            elif level == "WARNING" and filters.get("WARNING"):
                should_send = True
            elif filters.get(category):
                should_send = True
            
            if not should_send:
                logger.debug(f"send_batched_logs: filtered out [{level}] {category}: {message[:50]}")
                continue
            
            if category not in grouped_logs:
                grouped_logs[category] = []
            grouped_logs[category].append(f"[{level}] {message}")
        
        logger.info(f"send_batched_logs: {len(grouped_logs)} categories to send: {list(grouped_logs.keys())}")
        
        # Send grouped logs
        from telegram import Bot
        bot = Bot(token=self.bot_token)
        
        for category, messages in grouped_logs.items():
            formatted_messages = "\n".join(messages[:10])  # Max 10 per category
            full_message = f"*{category.upper()}*\n{formatted_messages}"
            
            try:
                logger.info(f"send_batched_logs: sending to category '{category}', {len(messages)} messages")
                await bot.send_message(
                    chat_id=self.chat_id,
                    text=full_message,
                    parse_mode="Markdown",
                )
                sent_count += 1
                logger.info(f"send_batched_logs: sent to '{category}'")
            except Exception as e:
                logger.error(f"Telegram batch log send failed for {category}: {e}", exc_info=True)
        
        logger.info(f"send_batched_logs: total sent={sent_count}")
        return sent_count

    async def test_connection(self) -> bool:
        """Test Telegram connection.
        
        Returns:
            True if connection is successful
        """
        if not self.is_configured():
            return False
        
        try:
            from telegram import Bot
            bot = Bot(token=self.bot_token)
            await bot.send_message(
                chat_id=self.chat_id,
                text="🔔 Telegram notification test successful!",
            )
            logger.info("Telegram connection test successful")
            return True
        except Exception as e:
            logger.error(f"Telegram connection test failed: {e}")
            return False