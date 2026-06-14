"""Load and persist exchanges.yaml with Pydantic validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from src.data.models import ExchangeConfig, DEFAULT_SYMBOLS


class SymbolConfig(BaseModel):
    """Symbol configuration with manual and auto lists."""
    manual: list[str] = Field(default_factory=list)
    auto: list[str] = Field(default_factory=list)
    
    @property
    def all_symbols(self) -> list[str]:
        """Combine manual and auto symbols, removing duplicates while preserving order."""
        seen = set()
        result = []
        for sym in self.manual + self.auto:
            cleaned = sym.strip().upper()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                result.append(cleaned)
        return result


class AppConfig(BaseModel):
    """Root configuration from exchanges.yaml."""

    trade_amount_per_leg: float = Field(default=10000.0, gt=0.0)
    liquidity_threshold: float = Field(default=0.1, ge=0.0)
    top_n_signals: int = Field(default=10, ge=1, le=10)
    
    # New symbol configuration structure
    symbols: SymbolConfig | list[str] = Field(default_factory=SymbolConfig)
    
    exchanges: list[ExchangeConfig] = Field(default_factory=list)
    notifications: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode='before')
    @classmethod
    def migrate_symbols(cls, data: Any) -> Any:
        """Migrate old list-based symbols to new structure."""
        if isinstance(data, dict) and 'symbols' in data:
            symbols = data['symbols']
            # If symbols is a list (old format), migrate to manual list
            if isinstance(symbols, list):
                cleaned = [s.strip().upper() for s in symbols if s and s.strip()]
                if cleaned:
                    data['symbols'] = SymbolConfig(manual=cleaned, auto=[])
        return data

    @property
    def all_symbols(self) -> list[str]:
        """Get all symbols (combined manual + auto)."""
        if isinstance(self.symbols, SymbolConfig):
            return self.symbols.all_symbols
        elif isinstance(self.symbols, list):
            return [s.strip().upper() for s in self.symbols if s and s.strip()]
        return list(DEFAULT_SYMBOLS)

    @field_validator("trade_amount_per_leg")
    @classmethod
    def trade_amount_positive(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("trade_amount_per_leg must be positive")
        return value

    @field_validator("liquidity_threshold")
    @classmethod
    def liquidity_non_negative(cls, value: float) -> float:
        if value < 0:
            raise ValueError("liquidity_threshold must be non-negative")
        return value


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
        
        # Custom serialization to preserve YAML structure
        payload = {
            "trade_amount_per_leg": config.trade_amount_per_leg,
            "liquidity_threshold": config.liquidity_threshold,
            "top_n_signals": config.top_n_signals,
        }
        
        # Serialize symbols
        if isinstance(config.symbols, SymbolConfig):
            payload["symbols"] = {
                "manual": config.symbols.manual,
                "auto": config.symbols.auto,
            }
        elif isinstance(config.symbols, list):
            payload["symbols"] = config.symbols
        
        payload["exchanges"] = [ex.model_dump(mode="json") for ex in config.exchanges]
        payload["notifications"] = config.notifications
        
        with self.path.open("w", encoding="utf-8") as fh:
            yaml.safe_dump(payload, fh, allow_unicode=True, sort_keys=False)

    def update_trade_amount(self, amount: float) -> AppConfig:
        config = self.load()
        config = config.model_copy(update={"trade_amount_per_leg": amount})
        self.save(config)
        return config
    
    def add_manual_symbol(self, symbol: str) -> AppConfig:
        """Add a symbol to manual list."""
        config = self.load()
        if not isinstance(config.symbols, SymbolConfig):
            config.symbols = SymbolConfig(manual=list(config.symbols) if isinstance(config.symbols, list) else [], auto=[])
        
        cleaned = symbol.strip().upper()
        if cleaned and cleaned not in config.symbols.manual:
            config.symbols.manual.append(cleaned)
            self.save(config)
        return config
    
    def remove_manual_symbol(self, symbol: str) -> AppConfig:
        """Remove a symbol from manual list."""
        config = self.load()
        if isinstance(config.symbols, SymbolConfig):
            cleaned = symbol.strip().upper()
            config.symbols.manual = [s for s in config.symbols.manual if s != cleaned]
            self.save(config)
        return config
    
    def set_auto_symbols(self, symbols: list[str]) -> AppConfig:
        """Replace auto symbols list (called by CoinGlass scraper)."""
        config = self.load()
        if not isinstance(config.symbols, SymbolConfig):
            config.symbols = SymbolConfig(
                manual=list(config.symbols) if isinstance(config.symbols, list) else [],
                auto=[]
            )
        
        cleaned = [s.strip().upper() for s in symbols if s and s.strip()]
        config.symbols.auto = cleaned
        self.save(config)
        return config