"""Pydantic models for raw and normalized funding data."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ExchangeId = str

DEFAULT_SYMBOLS: list[str] = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]


class DataSourceKind(str, Enum):
    REST = "rest"
    WEBSOCKET = "websocket"
    WEB = "web"


class RawFundingData(BaseModel):
    """Single raw funding row from an exchange API or scraper."""

    exchange_id: str
    symbol: str
    funding_rate: float
    mark_price: float
    open_interest: float | None = None
    volume_24h: float | None = None
    timestamp: datetime | None = None
    funding_interval_minutes: int = Field(default=480, ge=1)
    next_funding_time: datetime | None = None

    @field_validator("funding_rate")
    @classmethod
    def rate_in_range(cls, value: float) -> float:
        if not -1.0 <= value <= 1.0:
            msg = "funding_rate must be in [-1.0, 1.0]"
            raise ValueError(msg)
        return value

    @field_validator("mark_price")
    @classmethod
    def price_positive(cls, value: float) -> float:
        if value <= 0:
            msg = "mark_price must be > 0"
            raise ValueError(msg)
        return value


class NormalizedFundingData(BaseModel):
    """Validated funding snapshot for one symbol on one exchange."""

    model_config = ConfigDict(frozen=True)

    exchange_id: str
    symbol: str
    funding_rate: float = Field(ge=-1.0, le=1.0)
    mark_price: float = Field(gt=0.0)
    open_interest: float = Field(default=0.0, ge=0.0)
    volume_24h: float = Field(default=0.0, ge=0.0)
    source: DataSourceKind
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    funding_interval_minutes: int = Field(
        default=480, ge=1
    )  # Default 8 hours for most exchanges
    next_funding_time: datetime | None = None


class ExchangeConfig(BaseModel):
    """Exchange entry from config/exchanges.yaml."""

    id: str
    name: str
    enabled: bool = True
    priority: list[Literal["rest", "websocket", "web"]] = Field(
        default_factory=lambda: ["rest", "websocket", "web"],
    )
    default_commission: float = Field(ge=0.0, le=0.01)
    commission: float | None = Field(default=None, ge=0.0, le=0.01)

    # API credentials (optional, for authenticated endpoints)
    api_key: str | None = Field(default=None, description="API key for exchange")
    api_secret: str | None = Field(default=None, description="API secret for exchange")
    api_passphrase: str | None = Field(
        default=None,
        description="API passphrase for exchange (required for OKX, BitGet)",
    )
    api_url: str | None = Field(default=None, description="Custom API URL (optional)")

    # Market type: spot or futures (futures needed for funding rates)
    market_type: Literal["spot", "futures", "swap"] = Field(
        default="futures",
        description="Market type: spot, futures, or swap (required for funding rates)",
    )

    # WebSocket fetcher tuning (per-exchange overrides)
    ws_dynamic: bool = True
    ws_concurrency: int = Field(default=10, ge=1)
    ws_max_concurrency: int | None = Field(default=None, ge=1)
    ws_timeout: float = Field(default=5.0, gt=0.0)
    ws_retries: int = Field(default=2, ge=0)
    ws_backoff_base: float = Field(default=0.5, gt=0.0)
    ws_scale_up_threshold: float = Field(default=0.05, gt=0.0)
    ws_scale_down_idle: float = Field(default=5.0, gt=0.0)

    # Symbol normalization masks for different exchange formats
    # Supported: "/USDT" (BTC/USDT), "-USDT" (BTC-USDT), "USDT" (BTCUSDT), ".USDT.P" (BTC-USDT.P)
    symbol_format: str = Field(
        default="/USDT",
        description="Format used by exchange: /USDT, -USDT, USDT, .USDT.P",
    )

    def effective_commission(self) -> float:
        return (
            self.commission if self.commission is not None else self.default_commission
        )

    def normalize_symbol(self, raw_symbol: str) -> str:
        """Нормализовать символ в стандартный формат BTC/USDT."""
        symbol = raw_symbol.strip().upper()

        # Если уже в стандартном формате, вернуть
        if "/" in symbol:
            return symbol

        # Удалить известные суффиксы и нормализовать
        # Попробуем найти USDT в символе и вернуть base/USDT
        if "USDT" not in symbol:
            # Если USDT нет, добавить
            return f"{symbol}/USDT"

        # Найти и извлечь base часть (всё до USDT)
        idx = symbol.find("USDT")
        base = symbol[:idx]

        # Очистить от разделителей в конце base
        base = base.rstrip("-./")

        if not base:
            return symbol

        return f"{base}/USDT"


class ArbitrageSignal(BaseModel):
    """Arbitrage opportunity (used by engine/output layers)."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    leg_long_exchange: str
    leg_short_exchange: str
    funding_rate_long: float
    funding_rate_short: float
    spread_fund: float
    net_profit: float
    pnl_pct: float
    capital: float
    total_commissions: float
    liquidity_score: float = Field(ge=0.0)
    source_status: dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Funding timing info
    funding_interval_minutes: int = Field(default=480, ge=1)  # Default 8 hours
    next_funding_long_time: datetime | None = None
    next_funding_short_time: datetime | None = None

    @field_validator("spread_fund")
    @classmethod
    def spread_nonzero(cls, value: float) -> float:
        if value == 0.0:
            raise ValueError("spread_fund must not be zero")
        return value

    def model_dump_serializable(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        data["created_at"] = self.created_at.isoformat()
        # Format funding times as ISO strings
        if self.next_funding_long_time:
            data["next_funding_long_time"] = self.next_funding_long_time.isoformat()
        if self.next_funding_short_time:
            data["next_funding_short_time"] = self.next_funding_short_time.isoformat()
        return data
