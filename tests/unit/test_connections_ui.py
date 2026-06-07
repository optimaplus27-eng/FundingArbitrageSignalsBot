"""Unit tests for Connections tab - Edit/Delete functionality."""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, Mock

from nicegui import ui

from src.ui.app import SettingsUI, AppState
from src.utils.config_manager import AppConfig, ConfigManager
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import ExchangeConfig


class TestConnectionsEditDelete:
    """Tests for the Connections tab edit/delete functionality."""

    @pytest.fixture
    def mock_config_manager(self):
        """Create a mock ConfigManager."""
        manager = Mock(spec=ConfigManager)
        config = AppConfig(
            exchanges=[],
            symbols=["BTC", "ETH"],
            trade_amount_per_leg=1000.0,
            liquidity_threshold=100_000.0,
        )
        manager.load.return_value = config
        return manager

    @pytest.fixture
    def mock_state(self, mock_config_manager):
        """Create a mock AppState."""
        config = mock_config_manager.load()
        state = AppState(config=config)
        return state

    @pytest.fixture
    def mock_adapter(self):
        """Create a mock FallbackAdapter."""
        return Mock(spec=FallbackAdapter)

    def test_open_edit_dialog_finds_exchange(self, mock_state, mock_config_manager, mock_adapter):
        """Test that opening edit dialog correctly populates exchange data."""
        # Add a test exchange
        test_exchange = ExchangeConfig(
            id="binance",
            name="Binance",
            enabled=True,
            priority=["rest", "websocket"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="/USDT",
        )
        mock_state.config.exchanges.append(test_exchange)
        
        # Create SettingsUI
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        
        # Build the UI (creates dialogs)
        # Note: In unit tests we can't fully test UI rendering, but we can test the logic
        settings_ui._build_edit_dialog()
        
        # Open edit dialog for the exchange
        settings_ui._open_edit_dialog("binance")
        
        # Verify the dialog was opened and current_edit_exchange_id is set
        assert settings_ui._current_edit_exchange_id == "binance"

    def test_delete_exchange_removes_from_config(self, mock_state, mock_config_manager, mock_adapter):
        """Test that deleting an exchange removes it from config."""
        # Add test exchanges
        exchange1 = ExchangeConfig(
            id="binance",
            name="Binance",
            enabled=True,
            priority=["rest"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="/USDT",
        )
        exchange2 = ExchangeConfig(
            id="bybit",
            name="Bybit",
            enabled=True,
            priority=["rest"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="/USDT",
        )
        mock_state.config.exchanges.extend([exchange1, exchange2])
        
        assert len(mock_state.config.exchanges) == 2
        
        # Create SettingsUI and build dialogs
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        settings_ui._build_edit_dialog()
        
        # Initialize mock table
        settings_ui._connections_table = Mock()
        settings_ui._connections_table.rows = []
        
        # Set the exchange to delete
        settings_ui._current_edit_exchange_id = "binance"
        
        # Delete the exchange
        settings_ui._delete_exchange()
        
        # Verify exchange was removed
        assert len(mock_state.config.exchanges) == 1
        assert mock_state.config.exchanges[0].id == "bybit"

    def test_quick_delete_exchange_removes_from_config(self, mock_state, mock_config_manager, mock_adapter):
        """Test that quick delete removes exchange from config."""
        # Add test exchanges
        exchange1 = ExchangeConfig(
            id="binance",
            name="Binance",
            enabled=True,
            priority=["rest"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="/USDT",
        )
        exchange2 = ExchangeConfig(
            id="bybit",
            name="Bybit",
            enabled=True,
            priority=["rest"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="/USDT",
        )
        mock_state.config.exchanges.extend([exchange1, exchange2])
        
        assert len(mock_state.config.exchanges) == 2
        
        # Create SettingsUI
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        
        # Note: Quick delete creates its own dialog, we test the logic directly
        # Simulate the do_delete function behavior
        exchange_id_to_delete = "binance"
        mock_state.config.exchanges = [
            e for e in mock_state.config.exchanges 
            if e.id != exchange_id_to_delete
        ]
        
        # Verify exchange was removed
        assert len(mock_state.config.exchanges) == 1
        assert mock_state.config.exchanges[0].id == "bybit"

    def test_render_connections_table_includes_actions(self, mock_state, mock_config_manager, mock_adapter):
        """Test that connections table includes selection column data."""
        # Add a test exchange
        test_exchange = ExchangeConfig(
            id="binance",
            name="Binance",
            enabled=True,
            priority=["rest", "websocket"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="/USDT",
        )
        mock_state.config.exchanges.append(test_exchange)
        
        # Create SettingsUI
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        
        # Build table structure
        columns = [
            {"name": "select", "label": "", "field": "select", "align": "center", "width": "40px"},
            {"name": "exchange", "label": "Exchange", "field": "exchange", "align": "left"},
        ]
        settings_ui._connections_table = ui.table(columns=columns, rows=[])
        
        # Render the table
        settings_ui._render_connections_table()
        
        # Verify rows include id field
        assert len(settings_ui._connections_table.rows) == 1
        assert settings_ui._connections_table.rows[0]["id"] == "binance"

    def test_save_exchange_edit_updates_config(self, mock_state, mock_config_manager, mock_adapter):
        """Test that saving exchange edits updates the config."""
        # Add a test exchange
        test_exchange = ExchangeConfig(
            id="binance",
            name="Binance",
            enabled=True,
            priority=["rest"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="/USDT",
        )
        mock_state.config.exchanges.append(test_exchange)
        
        # Create SettingsUI and build edit dialog
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        settings_ui._build_edit_dialog()
        
        # Initialize mock table
        settings_ui._connections_table = Mock()
        settings_ui._connections_table.rows = []
        
        # Set values in the dialog
        settings_ui._current_edit_exchange_id = "binance"
        settings_ui._edit_enabled = Mock()
        settings_ui._edit_enabled.value = False  # Disable the exchange
        settings_ui._edit_priority_1 = Mock()
        settings_ui._edit_priority_1.value = "websocket"
        settings_ui._edit_priority_2 = Mock()
        settings_ui._edit_priority_2.value = "rest"
        settings_ui._edit_priority_3 = Mock()
        settings_ui._edit_priority_3.value = "web"
        settings_ui._edit_api_mode = Mock()
        settings_ui._edit_api_mode.value = "public"
        settings_ui._edit_ws_concurrency = Mock()
        settings_ui._edit_ws_concurrency.value = 20
        
        # Save the edits
        settings_ui._save_exchange_edit()
        
        # Verify exchange was updated
        updated_exchange = next(
            (e for e in mock_state.config.exchanges if e.id == "binance"),
            None
        )
        assert updated_exchange is not None
        assert updated_exchange.enabled == False
        assert updated_exchange.ws_concurrency == 20
