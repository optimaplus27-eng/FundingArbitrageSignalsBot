"""Unit tests for health check and auto-reconnect functionality."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, Mock, patch

import pytest

from src.ui.app import SettingsUI, AppState
from src.utils.config_manager import AppConfig
from src.data.models import ExchangeConfig


class TestHealthCheck:
    """Tests for health check and auto-reconnect functionality."""

    @pytest.fixture
    def mock_config_manager(self):
        """Create a mock ConfigManager."""
        from src.utils.config_manager import SymbolConfig
        manager = Mock()
        config = AppConfig(
            exchanges=[],
            symbols=SymbolConfig(manual=["BTC/USDT"], auto=[]),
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
        adapter = Mock()
        adapter.fetch_many = AsyncMock(return_value=[])
        adapter.all_statuses = Mock(return_value={})
        adapter.get_status = Mock(return_value=Mock(indicator="GREEN"))
        return adapter

    @pytest.mark.asyncio
    async def test_health_check_success(self, mock_state, mock_config_manager, mock_adapter):
        """Test that health check passes for healthy exchange."""
        # Add a test exchange
        exchange = ExchangeConfig(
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
        mock_state.config.exchanges.append(exchange)
        
        # Create SettingsUI
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        
        # Run health check
        await settings_ui._health_check_all_connections()
        
        # Verify fetch was called
        mock_adapter.fetch_many.assert_called_once()
        assert mock_state.source_indicators.get("binance") == "GREEN"

    @pytest.mark.asyncio
    async def test_health_check_timeout_triggers_reconnect(self, mock_state, mock_config_manager, mock_adapter):
        """Test that timeout triggers reconnect attempt."""
        # Add a test exchange
        exchange = ExchangeConfig(
            id="bybit",
            name="Bybit",
            enabled=True,
            priority=["rest"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="USDT",
        )
        mock_state.config.exchanges.append(exchange)
        
        # Track call count
        call_count = 0
        
        async def mock_fetch(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise asyncio.TimeoutError()  # First call fails
            return []  # Subsequent calls succeed
        
        mock_adapter.fetch_many = mock_fetch
        mock_adapter.get_status.return_value = Mock(indicator="GREEN")
        mock_adapter._statuses = {}
        
        # Create SettingsUI
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        
        # Run health check
        await settings_ui._health_check_all_connections()
        
        # Verify reconnect was attempted (initial + reconnect = 2 calls)
        assert call_count >= 2
        # Status should be updated to success after reconnect
        assert mock_state.source_indicators.get("bybit") == "GREEN"

    @pytest.mark.asyncio
    async def test_reconnect_success(self, mock_state, mock_config_manager, mock_adapter):
        """Test that reconnect succeeds after initial failure."""
        # Add a test exchange
        exchange = ExchangeConfig(
            id="okx",
            name="OKX",
            enabled=True,
            priority=["rest"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="-USDT",
        )
        mock_state.config.exchanges.append(exchange)
        
        # First call fails, second succeeds
        mock_adapter.fetch_many = AsyncMock(side_effect=[
            asyncio.TimeoutError(),  # Initial failure
            []  # Reconnect success
        ])
        mock_adapter.get_status.return_value = Mock(indicator="GREEN")
        mock_adapter._statuses = {}
        
        # Create SettingsUI
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        
        # Run health check (which triggers reconnect)
        await settings_ui._health_check_all_connections()
        
        # Verify status updated to success
        assert mock_state.source_indicators.get("okx") == "GREEN"

    @pytest.mark.asyncio
    async def test_reconnect_failure(self, mock_state, mock_config_manager, mock_adapter):
        """Test that reconnect failure sets error status."""
        # Add a test exchange
        exchange = ExchangeConfig(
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
        mock_state.config.exchanges.append(exchange)
        
        # Always fail
        mock_adapter.fetch_many = AsyncMock(side_effect=Exception("Connection refused"))
        
        # Create SettingsUI
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        
        # Run reconnect
        await settings_ui._reconnect_exchange("binance")
        
        # Verify status set to error
        assert mock_state.source_indicators.get("binance") == "RED"

    def test_manual_health_check_exists(self, mock_state, mock_config_manager, mock_adapter):
        """Test that manual health check button handler exists."""
        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        
        # Verify method exists and is callable
        assert hasattr(settings_ui, '_manual_health_check')
        assert callable(settings_ui._manual_health_check)

    def test_health_check_timer_configured(self, mock_state, mock_config_manager, mock_adapter):
        """Health check timer is wired in _setup_initial_refresh at 60s."""
        import inspect

        from src.ui.app import SettingsUI

        source = inspect.getsource(SettingsUI._setup_initial_refresh)
        assert "_health_check_timer = ui.timer" in source
        assert "_health_check_all_connections" in source
        assert "60.0" in source

    @pytest.mark.asyncio
    async def test_health_check_success_bitget(self, mock_state, mock_config_manager, mock_adapter):
        """Bitget uses the same health-check path and ws_timeout as other exchanges."""
        exchange = ExchangeConfig(
            id="bitget",
            name="BitGet",
            enabled=True,
            priority=["rest"],
            default_commission=0.0006,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="USDT",
            api_passphrase="test",
        )
        mock_state.config.exchanges.append(exchange)

        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        await settings_ui._health_check_all_connections()

        mock_adapter.fetch_many.assert_called_once()
        assert mock_state.source_indicators.get("bitget") == "GREEN"

    @pytest.mark.asyncio
    async def test_reconnect_bitget_uses_config_timeout(
        self, mock_state, mock_config_manager, mock_adapter
    ):
        """Reconnect uses fetch_timeout_seconds(ex.ws_timeout), not a hardcoded value."""
        exchange = ExchangeConfig(
            id="bitget",
            name="BitGet",
            enabled=True,
            priority=["rest"],
            default_commission=0.0006,
            ws_concurrency=10,
            ws_timeout=12.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="USDT",
        )
        mock_config_manager.load.return_value.exchanges.append(exchange)

        timeouts: list[float] = []
        original_wait_for = asyncio.wait_for

        async def capture_wait_for(coro, timeout=None, **kwargs):
            if timeout is not None:
                timeouts.append(timeout)
            return await original_wait_for(coro, timeout=timeout, **kwargs)

        mock_adapter.fetch_many = AsyncMock(return_value=[])
        mock_adapter.get_status.return_value = Mock(indicator="GREEN")

        settings_ui = SettingsUI(mock_state, mock_config_manager, mock_adapter)
        with patch("src.ui.app.asyncio.wait_for", side_effect=capture_wait_for):
            await settings_ui._reconnect_exchange("bitget")

        assert timeouts == [12.0]