"""Shared helpers for exchange connection timeouts and status."""

from __future__ import annotations

from src.data.models import ExchangeConfig


def fetch_timeout_seconds(exchange: ExchangeConfig) -> float:
    """Per-exchange fetch timeout from config (same for all exchanges)."""
    return float(exchange.ws_timeout)
