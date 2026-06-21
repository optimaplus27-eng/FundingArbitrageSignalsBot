"""Regression tests for audit fixes: filters, adapter reload, notifications."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, Mock, patch

import pytest

from src.core.signal_filters import prepare_home_filtered_signals, sort_signals
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import ExchangeConfig, NormalizedFundingData, DataSourceKind
from src.output.telegram_notifier import TelegramNotifier
from src.ui.app import SettingsUI, AppState
from src.utils.config_manager import AppConfig
from tests.unit.test_signal_filters import create_test_signal


class TestSortByFundingToggle:
    def test_pnl_only_sort_when_funding_sort_disabled(self) -> None:
        signals = [
            create_test_signal(symbol="BTC/USDT", pnl_pct=1.0),
            create_test_signal(symbol="ETH/USDT", pnl_pct=3.0, next_funding_minutes=30),
        ]
        sorted_signals = prepare_home_filtered_signals(
            signals,
            min_net_profit=0.0,
            require_positive_pnl=False,
            funding_time_filter="All signals",
            sort_by_funding_first=False,
        )
        assert [s.symbol for s in sorted_signals] == ["ETH/USDT", "BTC/USDT"]

    def test_funding_sort_when_enabled(self) -> None:
        now = datetime.now(timezone.utc)
        signals = [
            create_test_signal(symbol="BTC/USDT", pnl_pct=3.0, next_funding_minutes=120),
            create_test_signal(symbol="ETH/USDT", pnl_pct=1.0, next_funding_minutes=30),
        ]
        sorted_signals = sort_signals(signals, sort_by_funding_first=True, now=now)
        assert sorted_signals[0].symbol == "ETH/USDT"


class TestTelegramNotificationFilters:
    @pytest.mark.asyncio
    async def test_info_logs_respect_category_checkboxes(self) -> None:
        notifier = TelegramNotifier(
            bot_token="123456:ABCdefGHIjklMNOpqrsTUVwxyz",
            chat_id="123456789",
        )
        logs = [
            {"level": "INFO", "category": "connections", "message": "Connected"},
            {"level": "INFO", "category": "coinglass", "message": "Parsed"},
            {"level": "INFO", "category": "signals", "message": "New signal"},
        ]
        filters = {
            "ERROR": False,
            "WARNING": False,
            "connections": True,
            "coinglass": False,
            "signals": False,
        }

        with patch("telegram.Bot") as mock_bot_cls:
            mock_bot = AsyncMock()
            mock_bot_cls.return_value = mock_bot
            sent = await notifier.send_batched_logs(logs, filters)

        assert sent == 1
        mock_bot.send_message.assert_called_once()
        assert "connections" in mock_bot.send_message.call_args.kwargs["text"].lower()

    @pytest.mark.asyncio
    async def test_no_logs_when_all_filters_disabled(self) -> None:
        notifier = TelegramNotifier(
            bot_token="123456:ABCdefGHIjklMNOpqrsTUVwxyz",
            chat_id="123456789",
        )
        logs = [{"level": "INFO", "category": "connections", "message": "Connected"}]
        filters = {
            "ERROR": False,
            "WARNING": False,
            "connections": False,
            "coinglass": False,
            "signals": False,
        }

        with patch("telegram.Bot") as mock_bot_cls:
            mock_bot = AsyncMock()
            mock_bot_cls.return_value = mock_bot
            sent = await notifier.send_batched_logs(logs, filters)

        assert sent == 0
        mock_bot.send_message.assert_not_called()


class TestFallbackAdapterReload:
    @pytest.mark.asyncio
    async def test_reload_from_config_updates_priority(self) -> None:
        async def ok_rest(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
            return [
                NormalizedFundingData(
                    exchange_id=ex_id,
                    symbol=symbol,
                    funding_rate=0.0001,
                    mark_price=65000.0,
                    source=DataSourceKind.REST,
                )
            ]

        configs = [
            ExchangeConfig(
                id="binance",
                name="Binance",
                enabled=True,
                priority=["rest"],
                default_commission=0.0004,
            )
        ]
        adapter = FallbackAdapter(configs, rest_fetcher=ok_rest)
        row = await adapter.fetch("binance", "BTC/USDT")
        assert row.source == DataSourceKind.REST

        updated_config = AppConfig(
            exchanges=[
                ExchangeConfig(
                    id="binance",
                    name="Binance",
                    enabled=True,
                    priority=["websocket", "rest"],
                    default_commission=0.0004,
                )
            ],
            symbols=["BTC/USDT"],
        )

        async def ok_ws(ex_id: str, symbol: str) -> list[NormalizedFundingData]:
            return [
                NormalizedFundingData(
                    exchange_id=ex_id,
                    symbol=symbol,
                    funding_rate=0.0002,
                    mark_price=65000.0,
                    source=DataSourceKind.WEBSOCKET,
                )
            ]

        adapter._fetchers = adapter._build_fetchers_from_funcs(ok_rest, ok_ws, None)
        adapter._fetchers_by_kind = {}
        for fetcher in adapter._fetchers:
            if fetcher.source_kind not in adapter._fetchers_by_kind:
                adapter._fetchers_by_kind[fetcher.source_kind] = fetcher

        adapter.reload_from_config(updated_config)
        assert adapter._exchanges["binance"].priority == ["websocket", "rest"]

    def test_reload_updates_symbols(self) -> None:
        configs = [
            ExchangeConfig(
                id="binance",
                name="Binance",
                enabled=True,
                priority=["rest"],
                default_commission=0.0004,
            )
        ]
        adapter = FallbackAdapter(configs, symbols=["BTC/USDT"])
        config = AppConfig(exchanges=configs, symbols=["ETH/USDT", "SOL/USDT"])
        adapter.reload_from_config(config)
        assert adapter.symbols == ["ETH/USDT", "SOL/USDT"]


class TestCoinGlassCachePrune:
    def test_prune_removes_expired_and_caps_size(self) -> None:
        from src.data.fetchers import CoinGlassFundingFetcher

        fetcher = CoinGlassFundingFetcher()
        now = 1000.0
        for i in range(25):
            fetcher._cache[f"key{i}"] = (now - 120.0, [])
        fetcher._prune_cache(now)
        assert len(fetcher._cache) <= 20


class TestSettingsUIPersistence:
    def test_persist_home_settings_saves_to_manager(self) -> None:
        from src.utils.config_manager import ConfigManager

        manager = Mock(spec=ConfigManager)
        config = AppConfig()
        manager.load.return_value = config
        state = AppState(config=config)
        ui = SettingsUI(state, manager, adapter=None)

        ui._persist_home_settings(min_net_profit=0.0, funding_time_filter="1h")
        manager.save.assert_called_once()
        saved_config = manager.save.call_args[0][0]
        home = saved_config.notifications["home"]
        assert home["min_net_profit"] == 0.0
        assert home["funding_time_filter"] == "1h"
