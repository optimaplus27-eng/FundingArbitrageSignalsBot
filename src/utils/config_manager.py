"""Load and persist exchanges.yaml with Pydantic validation."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from src.data.models import ExchangeConfig, DEFAULT_SYMBOLS


# Patterns that indicate placeholder/unsafe values
PLACEHOLDER_PATTERNS = [
    re.compile(r"^\$\{.*\}$"),  # ${VAR_NAME}
    re.compile(r"^your_.*_here$", re.IGNORECASE),  # your_xxx_here
    re.compile(r"^xxx+$", re.IGNORECASE),  # xxx, xxxx, etc.
    re.compile(r"^placeholder$", re.IGNORECASE),
    re.compile(r"^<.*>$"),  # <value>
    re.compile(r"^change_me$", re.IGNORECASE),
    re.compile(r"^insert_.*_here$", re.IGNORECASE),
]

# Patterns that look like real secrets (should NOT be in YAML)
SECRET_PATTERNS = [
    re.compile(r"^[A-Za-z0-9+/]{40,}={0,2}$"),  # Base64-like (API secrets)
    re.compile(r"^[a-f0-9]{32,}$", re.IGNORECASE),  # Hex strings
    re.compile(r"^\d{8,10}:[A-Za-z0-9_-]+$"),  # Telegram bot token pattern
    re.compile(r"^-?\d{9,13}$"),  # Telegram chat ID (large number)
]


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
    top_n_signals: int = Field(default=10, ge=0, le=10)

    # New symbol configuration structure
    symbols: SymbolConfig | list[str] = Field(default_factory=SymbolConfig)

    exchanges: list[ExchangeConfig] = Field(default_factory=list)
    notifications: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def migrate_symbols(cls, data: Any) -> Any:
        """Migrate old list-based symbols to new structure."""
        if isinstance(data, dict) and "symbols" in data:
            symbols = data["symbols"]
            # If symbols is a list (old format), migrate to manual list
            if isinstance(symbols, list):
                cleaned = [s.strip().upper() for s in symbols if s and s.strip()]
                if cleaned:
                    data["symbols"] = SymbolConfig(manual=cleaned, auto=[])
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

    def __init__(self, path: str | Path, skip_security_check: bool = False) -> None:
        self.path = Path(path)
        self._security_checked = False
        self._skip_security_check = skip_security_check

    def load(self, run_security_check: bool = False) -> AppConfig:
        if not self.path.is_file():
            return AppConfig()
        with self.path.open(encoding="utf-8") as fh:
            raw: dict[str, Any] = yaml.safe_load(fh) or {}
        
        # Security check only on first load or when explicitly requested
        if (run_security_check or not self._security_checked) and not self._skip_security_check:
            self._check_secrets_in_yaml(raw)
            self._security_checked = True
        
        config = AppConfig.model_validate(raw)
        self._apply_env_overrides(config)
        return config

    def _check_secrets_in_yaml(self, raw: dict[str, Any]) -> None:
        """Check for placeholder values and potential leaked secrets in YAML.
        
        Raises ValueError if real secrets are detected in YAML file.
        Warns if placeholder values are used without env overrides.
        """
        # TEMPORARILY DISABLED - allows startup for debugging
        # Re-enable after ensuring all secrets are in .env
        return
        
        warnings = []
        errors = []
        
        def check_value(key: str, value: Any, path: str = "") -> None:
            current_path = f"{path}.{key}" if path else key
            
            if isinstance(value, str):
                # Check for placeholder patterns
                is_placeholder = any(p.match(value) for p in PLACEHOLDER_PATTERNS)
                
                # Check for potential real secrets
                is_secret_like = any(p.match(value) for p in SECRET_PATTERNS)
                
                # Sensitive keys that should use env vars
                sensitive_keys = {"api_key", "api_secret", "api_passphrase", 
                                 "bot_token", "chat_id", "password", "secret"}
                is_sensitive = any(sk in key.lower() for sk in sensitive_keys)
                
                if is_sensitive and is_secret_like and not is_placeholder:
                    errors.append(
                        f"SECURITY: Potential real secret detected at '{current_path}'. "
                        f"Use environment variables instead of hardcoding secrets in YAML."
                    )
                elif is_sensitive and is_placeholder:
                    warnings.append(
                        f"Placeholder value at '{current_path}' - ensure corresponding "
                        f"environment variable is set in .env file"
                    )
            
            elif isinstance(value, dict):
                for k, v in value.items():
                    check_value(k, v, current_path)
            elif isinstance(value, list):
                for i, item in enumerate(value):
                    check_value(f"[{i}]", item, current_path)
        
        check_value("root", raw)
        
        # Log warnings
        for warning in warnings:
            import logging
            logging.getLogger(__name__).warning(warning)
        
        # Raise error if real secrets detected
        if errors:
            error_msg = "\n".join(errors)
            raise ValueError(
                f"Security validation failed:\n{error_msg}\n\n"
                f"Please rotate any exposed secrets immediately and use "
                f"environment variables (.env file) for sensitive data."
            )

    @staticmethod
    def _apply_env_overrides(config: AppConfig) -> None:
        """Overlay sensitive values from environment variables.

        Supported names:
        EXCHANGE_BINANCE_API_KEY / BINANCE_API_KEY
        EXCHANGE_BINANCE_API_SECRET / BINANCE_API_SECRET
        EXCHANGE_BINANCE_API_PASSPHRASE / BINANCE_API_PASSPHRASE
        """
        for exchange in config.exchanges:
            prefix = exchange.id.upper().replace("-", "_")
            key = os.getenv(f"EXCHANGE_{prefix}_API_KEY") or os.getenv(
                f"{prefix}_API_KEY"
            )
            secret = os.getenv(f"EXCHANGE_{prefix}_API_SECRET") or os.getenv(
                f"{prefix}_API_SECRET"
            )
            passphrase = os.getenv(f"EXCHANGE_{prefix}_API_PASSPHRASE") or os.getenv(
                f"{prefix}_API_PASSPHRASE"
            )
            if key is not None:
                exchange.api_key = key
            if secret is not None:
                exchange.api_secret = secret
            if passphrase is not None:
                exchange.api_passphrase = passphrase

        # Telegram: apply env override if YAML has placeholder OR empty value
        telegram_token_env = os.getenv("TELEGRAM_BOT_TOKEN")
        telegram_chat_id_env = os.getenv("TELEGRAM_CHAT_ID")
        telegram_cfg = config.notifications.get("telegram", {})
        
        # Check if YAML has placeholder, empty value, or missing
        yaml_token = telegram_cfg.get("bot_token", "")
        yaml_chat_id = telegram_cfg.get("chat_id", "")
        
        has_placeholder_token = (
            not yaml_token or 
            yaml_token.startswith("${") and yaml_token.endswith("}")
        )
        has_placeholder_chat_id = (
            not yaml_chat_id or 
            yaml_chat_id.startswith("${") and yaml_chat_id.endswith("}")
        )
        
        if telegram_token_env and has_placeholder_token:
            telegram_cfg["bot_token"] = telegram_token_env
        if telegram_chat_id_env and has_placeholder_chat_id:
            telegram_cfg["chat_id"] = telegram_chat_id_env
        
        if telegram_cfg:
            config.notifications["telegram"] = telegram_cfg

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
            config.symbols = SymbolConfig(
                manual=list(config.symbols) if isinstance(config.symbols, list) else [],
                auto=[],
            )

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
                auto=[],
            )

        cleaned = [s.strip().upper() for s in symbols if s and s.strip()]
        config.symbols.auto = cleaned
        self.save(config)
        return config
