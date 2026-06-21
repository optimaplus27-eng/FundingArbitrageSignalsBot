"""Central registry of supported exchanges (REST + WebSocket parity)."""

from __future__ import annotations

# All production exchanges must appear in both REST and WS layers.
SUPPORTED_EXCHANGES: frozenset[str] = frozenset(
    {"binance", "bybit", "okx", "bitget"}
)

SUPPORTED_REST_EXCHANGES = SUPPORTED_EXCHANGES
SUPPORTED_WS_EXCHANGES = SUPPORTED_EXCHANGES

# Exchanges requiring api_passphrase in config/UI.
PASSPHRASE_EXCHANGES: frozenset[str] = frozenset({"okx", "bitget"})

# Bitget mix API success code (v2).
BITGET_API_SUCCESS_CODES: frozenset[str] = frozenset({"00000", "0"})
