"""Home tab UI preferences persisted in config.notifications.home."""

from __future__ import annotations

from typing import Any

from src.utils.config_manager import AppConfig

DEFAULT_MIN_NET_PROFIT = 10.0

DEFAULT_HOME_SETTINGS: dict[str, Any] = {
    "sort_by_funding_first": True,
    "min_net_profit": DEFAULT_MIN_NET_PROFIT,
    "funding_time_filter": "All signals",
}


def _migrate_home_settings(home: dict[str, Any]) -> dict[str, Any]:
    """Map legacy positive_pnl_only flag to min_net_profit threshold."""
    if "min_net_profit" in home:
        return home
    if "positive_pnl_only" in home:
        enabled = bool(home.get("positive_pnl_only"))
        home = {
            **home,
            "min_net_profit": DEFAULT_MIN_NET_PROFIT if enabled else 0.0,
        }
    return home


def get_home_settings(config: AppConfig) -> dict[str, Any]:
    notifications = getattr(config, "notifications", None) or {}
    home = _migrate_home_settings(dict(notifications.get("home") or {}))
    return {**DEFAULT_HOME_SETTINGS, **home}


def with_home_settings(config: AppConfig, **updates: Any) -> AppConfig:
    notifications = dict(getattr(config, "notifications", None) or {})
    home = {**get_home_settings(config), **updates}
    notifications["home"] = home
    return config.model_copy(update={"notifications": notifications})
