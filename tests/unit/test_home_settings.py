"""Tests for Home tab settings persistence."""

from __future__ import annotations

from src.ui.home_settings import (
    DEFAULT_HOME_SETTINGS,
    get_home_settings,
    with_home_settings,
)
from src.utils.config_manager import AppConfig


def test_get_home_settings_defaults() -> None:
    config = AppConfig()
    settings = get_home_settings(config)
    assert settings == DEFAULT_HOME_SETTINGS


def test_with_home_settings_persists_values() -> None:
    config = AppConfig()
    updated = with_home_settings(
        config,
        sort_by_funding_first=False,
        min_net_profit=0.0,
        funding_time_filter="4h",
    )
    saved = get_home_settings(updated)
    assert saved["sort_by_funding_first"] is False
    assert saved["min_net_profit"] == 0.0
    assert saved["funding_time_filter"] == "4h"


def test_with_home_settings_merges_existing() -> None:
    config = AppConfig(
        notifications={
            "home": {
                "sort_by_funding_first": False,
                "positive_pnl_only": True,
                "funding_time_filter": "1h",
            }
        }
    )
    updated = with_home_settings(config, funding_time_filter="8h")
    saved = get_home_settings(updated)
    assert saved["sort_by_funding_first"] is False
    assert saved["min_net_profit"] == 10.0
    assert saved["funding_time_filter"] == "8h"
