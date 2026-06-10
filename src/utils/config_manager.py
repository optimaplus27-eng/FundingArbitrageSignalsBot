"""Load and persist exchanges.yaml with Pydantic validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

from src.data.models import ExchangeConfig, DEFAULT_SYMBOLS


class AppConfig(BaseModel):
    """Root configuration from exchanges.yaml."""

    trade_amount_per_leg: float = Field(default=10000.0, gt=0.0)
    liquidity_threshold: float = Field(default=0.1, ge=0.0)
    top_n_signals: int = Field(default=10, ge=1, le=10)
    symbols: list[str] = Field(default_factory=lambda: list(DEFAULT_SYMBOLS))
    exchanges: list[ExchangeConfig] = Field(default_factory=list)
    notifications: dict[str, Any] = Field(default_factory=dict)

    @field_validator("symbols")
    @classmethod
    def symbols_non_empty(cls, value: list[str]) -> list[str]:
        cleaned = [s.strip() for s in value if s and s.strip()]
        if not cleaned:
            msg = "symbols must contain at least one entry"
            raise ValueError(msg)
        return cleaned


class ConfigManager:
    """Read/write validated application config."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> AppConfig:
        if not self.path.is_file():
            return AppConfig()
        with self.path.open(encoding="utf-8") as fh:
            raw: dict[str, Any] = yaml.safe_load(fh) or {}
        return AppConfig.model_validate(raw)

    def save(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = config.model_dump(mode="json")
        with self.path.open("w", encoding="utf-8") as fh:
            yaml.safe_dump(payload, fh, allow_unicode=True, sort_keys=False)

    def update_trade_amount(self, amount: float) -> AppConfig:
        config = self.load()
        config = config.model_copy(update={"trade_amount_per_leg": amount})
        self.save(config)
        return config