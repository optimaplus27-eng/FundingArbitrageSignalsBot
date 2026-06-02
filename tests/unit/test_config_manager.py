"""Tests for config manager and AppState."""

from pathlib import Path

from src.ui.app import AppState
from src.utils.config_manager import AppConfig, ConfigManager


def test_config_manager_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "exchanges.yaml"
    manager = ConfigManager(path)
    config = AppConfig(
        trade_amount_per_leg=15000.0,
        exchanges=[
            {
                "id": "binance",
                "name": "Binance",
                "enabled": True,
                "priority": ["rest"],
                "default_commission": 0.0004,
            }
        ],
    )
    manager.save(config)
    loaded = manager.load()
    assert loaded.trade_amount_per_leg == 15000.0
    assert loaded.exchanges[0].id == "binance"


def test_config_manager_applies_ws_defaults_to_template(tmp_path: Path) -> None:
    path = tmp_path / "exchanges.yaml"
    manager = ConfigManager(path)
    config = AppConfig(
        exchanges=[
            {
                "id": "binance",
                "name": "Binance",
                "enabled": True,
                "priority": ["rest", "websocket"],
                "default_commission": 0.0004,
            }
        ],
    )
    manager.save(config)
    loaded = manager.load()
    exchange = loaded.exchanges[0]
    assert exchange.ws_dynamic is True
    assert exchange.ws_concurrency == 10
    assert exchange.ws_max_concurrency is None
    assert exchange.ws_timeout == 5.0
    assert exchange.ws_retries == 2
    assert exchange.ws_backoff_base == 0.5
    assert exchange.ws_scale_up_threshold == 0.05
    assert exchange.ws_scale_down_idle == 5.0


def test_update_trade_amount_persists(tmp_path: Path) -> None:
    path = tmp_path / "exchanges.yaml"
    manager = ConfigManager(path)
    manager.save(AppConfig(trade_amount_per_leg=10000.0))
    updated = manager.update_trade_amount(25000.0)
    assert updated.trade_amount_per_leg == 25000.0
    assert manager.load().trade_amount_per_leg == 25000.0


def test_config_manager_saves_ws_dynamic_fields(tmp_path: Path) -> None:
    path = tmp_path / "exchanges.yaml"
    manager = ConfigManager(path)
    config = AppConfig(
        exchanges=[
            {
                "id": "binance",
                "name": "Binance",
                "enabled": True,
                "priority": ["rest", "websocket"],
                "default_commission": 0.0004,
                "ws_dynamic": True,
                "ws_concurrency": 10,
                "ws_max_concurrency": 20,
                "ws_timeout": 4.0,
                "ws_retries": 1,
                "ws_backoff_base": 0.2,
                "ws_scale_up_threshold": 0.03,
                "ws_scale_down_idle": 6.0,
            }
        ]
    )
    manager.save(config)

    loaded = manager.load()
    exchange = loaded.exchanges[0]
    assert exchange.ws_dynamic is True
    assert exchange.ws_max_concurrency == 20
    assert exchange.ws_scale_up_threshold == 0.03
    assert exchange.ws_scale_down_idle == 6.0


def test_app_state_trade_amount_listener() -> None:
    config = AppConfig(trade_amount_per_leg=10000.0)
    state = AppState(config=config)
    seen: list[float] = []
    state.register_trade_amount_listener(seen.append)
    state.set_trade_amount(12000.0)
    assert state.trade_amount_per_leg == 12000.0
    assert seen == [12000.0]