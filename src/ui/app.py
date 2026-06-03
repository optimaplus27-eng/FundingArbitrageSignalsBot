"""NiceGUI settings interface for Funding Arbitrage Signals Bot."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import pandas as pd
from nicegui import ui

from src.core.signal_engine import SignalEngine, SignalEngineConfig
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import ExchangeConfig
from src.utils.config_manager import AppConfig, ConfigManager
from src.utils.metrics import get_metrics

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path("config/exchanges.yaml")


@dataclass
class AppState:
    """Mutable runtime state shared with orchestrator."""

    config: AppConfig
    source_indicators: dict[str, str] = field(default_factory=dict)
    _on_trade_amount_change: list[Callable[[float], None]] = field(default_factory=list)
    settings_ui: Any = None

    @property
    def trade_amount_per_leg(self) -> float:
        return self.config.trade_amount_per_leg

    def set_trade_amount(self, amount: float) -> None:
        self.config = self.config.model_copy(update={"trade_amount_per_leg": amount})
        for callback in self._on_trade_amount_change:
            callback(amount)

    def register_trade_amount_listener(self, callback: Callable[[float], None]) -> None:
        self._on_trade_amount_change.append(callback)


class SettingsUI:
    """Settings tab: exchanges, commissions, trade amount, source status."""

    def __init__(
        self,
        state: AppState,
        manager: ConfigManager,
        adapter: FallbackAdapter | None = None,
    ) -> None:
        self.state = state
        self.manager = manager
        self.adapter = adapter
        self._status_labels: dict[str, ui.label] = {}
        self._enabled_inputs: dict[str, ui.checkbox] = {}
        self._commission_inputs: dict[str, ui.number] = {}
        self._symbol_format_inputs: dict[str, ui.select] = {}
        self._symbol_format_custom_inputs: dict[str, ui.input] = {}
        self._symbol_format_preview: dict[str, ui.label] = {}
        self._trade_amount_input: ui.number | None = None
        self._symbols_container: ui.column | None = None
        self._new_symbol_input: ui.input | None = None
        self._home_table: ui.table | None = None
        self._home_data: list[dict[str, Any]] = []
        self._auto_refresh_timer: ui.timer | None = None
        # Connections panel
        self._connections_ui: Any = None
        self._connection_priority_inputs: dict[str, list[ui.select]] = {}

    def build(self) -> None:
        ui.label("Funding Arbitrage Signals Bot").classes("text-h4")
        # Собираем известные форматы символов из конфигурации + стандартные шаблоны
        default_formats = ["/USDT", "-USDT", "USDT", ".USDT.P"]
        configured_formats = [ex.symbol_format for ex in self.state.config.exchanges if getattr(ex, 'symbol_format', None)]
        self._known_formats = sorted(set(default_formats + configured_formats))
        with ui.tabs().classes("w-full") as tabs:
            home_tab = ui.tab("Home")
            connections_tab = ui.tab("Connections")
            settings_tab = ui.tab("Settings")
            symbols_tab = ui.tab("Symbols")
            metrics_tab = ui.tab("Metrics")
        with ui.tab_panels(tabs, value=home_tab).classes("w-full"):
            with ui.tab_panel(home_tab):
                self._build_home_panel()
            with ui.tab_panel(connections_tab):
                self._build_connections_panel()
            with ui.tab_panel(settings_tab):
                self._build_settings_panel()
            with ui.tab_panel(symbols_tab):
                self._build_symbols_panel()
            with ui.tab_panel(metrics_tab):
                self._build_metrics_panel()

        ui.timer(5.0, self._refresh_status_indicators)

        # Setup auto-refresh at minute :55 every hour
        self._setup_hourly_auto_refresh()

    def _setup_hourly_auto_refresh(self) -> None:
        """Setup timer to refresh data at minute :55 every hour."""
        from datetime import datetime
        
        def check_and_refresh():
            now = datetime.now()
            if now.minute == 55 and now.second < 30:
                asyncio.create_task(self._refresh_home_data())
        
        # Check every minute
        self._auto_refresh_timer = ui.timer(60.0, check_and_refresh, active=True)

    def _build_connections_panel(self) -> None:
        """Connections tab: Configure exchange API credentials."""
        ui.label("🔌 Exchange Connections").classes("text-h5 q-mb-md")
        ui.label(
            "Configure API credentials and connection settings for each exchange. "
            "Credentials are stored securely and used for authenticated API requests."
        ).classes("text-caption text-grey q-mb-md")

        # Info card
        with ui.card().classes("w-full q-pa-md q-mb-md"):
            with ui.row().classes("items-start gap-4"):
                ui.icon("info", color="primary", size="lg")
                with ui.column().classes("gap-1"):
                    ui.label("How to get API keys").classes("text-subtitle2")
                    ui.label("• Binance: https://www.binance.com/en/my/settings/api-management").classes("text-body2")
                    ui.label("• Bybit: https://www.bybit.com/en-US/api-key").classes("text-body2")
                    ui.label("• OKX: https://www.okx.com/account/my-api").classes("text-body2")
                    ui.label("• Enable 'Read' permission for market data").classes("text-body2")

        # Exchange configuration cards
        self._exchange_cards = ui.column().classes("w-full gap-4")
        self._exchange_inputs: dict[str, dict[str, Any]] = {}
        
        self._render_exchange_cards()
        
        # Save and Test buttons
        with ui.row().classes("q-mt-md gap-2"):
            ui.button("💾 Save All", on_click=self._save_connections).props("color=primary")
            ui.button("🧪 Test All", on_click=self._test_connections_all).props("color=secondary")

    def _render_exchange_cards(self) -> None:
        """Render configuration cards for each exchange."""
        self._exchange_cards.clear()
        self._exchange_inputs.clear()
        
        for ex in self.state.config.exchanges:
            with self._exchange_cards:
                self._render_exchange_card(ex)

    def _render_exchange_card(self, ex: Any) -> None:
        """Render a single exchange configuration card."""
        with ui.card().classes("w-full q-pa-md"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("account_balance", color="primary")
                ui.label(f"{ex.name} ({ex.id})").classes("text-subtitle1")
                ui.switch("Enabled", value=ex.enabled, on_change=lambda e, ex=ex: self._update_enabled(ex, e.value)).classes("ml-auto")
            
            ui.separator().classes("my-2")
            
            # API Mode selector
            has_credentials = bool(getattr(ex, 'api_key', None) and getattr(ex, 'api_secret', None))
            initial_mode = "private" if has_credentials else "public"
            with ui.row().classes("items-center gap-2 q-mb-md"):
                ui.icon("security", color="info", size="sm")
                api_mode = ui.select(
                    options=[
                        {"label": "Public API (no authentication)", "value": "public"},
                        {"label": "Private API (with authentication)", "value": "private"},
                    ],
                    value=None,  # Start with None, will be set after render
                    label="API Mode",
                    on_change=lambda e, ex=ex: self._update_api_mode(ex, e.value)
                ).classes("w-full")
            # Set value after creating the select element
            api_mode.set_value(initial_mode)
            
            # API Key and Secret (shown only in private mode)
            with ui.column().classes("w-full gap-4") as self._api_credentials_panel:
                api_key_input = ui.input(
                    label="API Key",
                    placeholder="Enter API key (optional for public API)",
                    password=True,
                    password_toggle_button=True,
                    on_change=lambda e, ex=ex: self._update_api_key(ex, e.value)
                ).classes("w-full")
                if has_credentials:
                    api_key_input.set_value(getattr(ex, 'api_key', ''))
                
                api_secret_input = ui.input(
                    label="API Secret",
                    placeholder="Enter API secret (optional for public API)",
                    password=True,
                    password_toggle_button=True,
                    on_change=lambda e, ex=ex: self._update_api_secret(ex, e.value)
                ).classes("w-full")
                if has_credentials:
                    api_secret_input.set_value(getattr(ex, 'api_secret', ''))
            
            # Connection method priority
            ui.label("Connection Priority").classes("text-caption q-mt-md")
            with ui.row().classes("gap-2"):
                ui.select(
                    ["rest", "websocket", "web"],
                    value=ex.priority[0] if ex.priority else "rest",
                    label="1st",
                    on_change=lambda e, ex=ex: self._update_priority(ex, 0, e.value)
                ).classes("w-1/3")
                ui.select(
                    ["rest", "websocket", "web"],
                    value=ex.priority[1] if len(ex.priority) > 1 else "websocket",
                    label="2nd",
                    on_change=lambda e, ex=ex: self._update_priority(ex, 1, e.value)
                ).classes("w-1/3")
                ui.select(
                    ["rest", "websocket", "web"],
                    value=ex.priority[2] if len(ex.priority) > 2 else "web",
                    label="3rd",
                    on_change=lambda e, ex=ex: self._update_priority(ex, 2, e.value)
                ).classes("w-1/3")
            
            # Market type selector
            ui.label("Market Type").classes("text-caption q-mt-md")
            market_type_value = getattr(ex, 'market_type', 'futures') or 'futures'
            market_type = ui.select(
                options=[
                    {"label": "Futures (for funding rates)", "value": "futures"},
                    {"label": "Swap", "value": "swap"},
                    {"label": "Spot", "value": "spot"},
                ],
                value=None,
                on_change=lambda e, ex=ex: self._update_market_type(ex, e.value)
            ).classes("w-full")
            market_type.set_value(market_type_value)
            
            # WebSocket settings
            ui.label("WebSocket Settings").classes("text-caption q-mt-md")
            with ui.row().classes("gap-4"):
                ui.number(
                    label="Concurrency",
                    value=ex.ws_concurrency,
                    min=1,
                    max=50,
                    step=1,
                    on_change=lambda e, ex=ex: self._update_ws_concurrency(ex, e.value)
                ).classes("w-1/4")
                ui.number(
                    label="Timeout (s)",
                    value=ex.ws_timeout,
                    min=1.0,
                    max=30.0,
                    step=0.5,
                    on_change=lambda e, ex=ex: self._update_ws_timeout(ex, e.value)
                ).classes("w-1/4")
                ui.number(
                    label="Retries",
                    value=ex.ws_retries,
                    min=0,
                    max=10,
                    step=1,
                    on_change=lambda e, ex=ex: self._update_ws_retries(ex, e.value)
                ).classes("w-1/4")
            
            # Custom API endpoint (optional)
            ui.label("Custom API Endpoint (optional)").classes("text-caption q-mt-md")
            custom_endpoint = ui.input(
                label="API URL",
                placeholder="https://api.example.com (leave empty for default)",
                value=getattr(ex, 'api_url', '') or '',
                on_change=lambda e, ex=ex: self._update_api_url(ex, e.value)
            ).classes("w-full")
            
            # Info about public API
            ui.label(
                "ℹ️ Public API: No authentication required. "
                "Some exchanges may have rate limits or limited data access."
            ).classes("text-caption text-grey q-mt-md")
            
            # Status indicator
            status = self._indicator_for(ex.id)
            mode_text = "Private API" if has_credentials else "Public API"
            ui.label(f"Status: {status} | Mode: {mode_text}").classes("text-caption text-grey q-mt-md")
            
    def _build_home_panel(self) -> None:
        """Home tab: Top 10 arbitrage opportunities by PNL."""
        ui.label("📊 Top Arbitrage Opportunities").classes("text-h5 q-mb-md")
        ui.label(
            "Top 10 coins ranked by net profit across all exchanges. Click Refresh to update."
        ).classes("text-caption text-grey q-mb-md")

        # Summary cards
        with ui.row().classes("w-full gap-4 q-mb-md"):
            with ui.card().classes("flex-grow p-4"):
                ui.icon("trending_up", size="lg", color="primary")
                ui.label("Best Opportunity").classes("text-subtitle2")
                self._home_best_pnl = ui.label("—").classes("text-h5 text-primary")

            with ui.card().classes("flex-grow p-4"):
                ui.icon("money", size="lg", color="success")
                ui.label("Avg Profit").classes("text-subtitle2")
                self._home_avg_pnl = ui.label("—").classes("text-h5 text-success")

            with ui.card().classes("flex-grow p-4"):
                ui.icon("sync", size="lg", color="info")
                ui.label("Total Signals").classes("text-subtitle2")
                self._home_total_signals = ui.label("0").classes("text-h5 text-info")

        # Table with arbitrage signals
        columns = [
            {"name": "symbol", "label": "Symbol", "field": "symbol", "align": "left", "sortable": True},
            {"name": "long_exchange", "label": "Long (Buy)", "field": "long_exchange", "align": "center", "sortable": True},
            {"name": "long_funding", "label": "Long Funding", "field": "long_funding", "align": "center", "sortable": True},
            {"name": "short_exchange", "label": "Short (Sell)", "field": "short_exchange", "align": "center", "sortable": True},
            {"name": "short_funding", "label": "Short Funding", "field": "short_funding", "align": "center", "sortable": True},
            {"name": "spread", "label": "Spread", "field": "spread", "align": "right", "sortable": True},
            {"name": "net_profit", "label": "Net Profit", "field": "net_profit", "align": "right", "sortable": True},
            {"name": "pnl_pct", "label": "ROI", "field": "pnl_pct", "align": "right", "sortable": True},
            {"name": "liquidity", "label": "Liquidity", "field": "liquidity", "align": "right", "sortable": True},
        ]

        self._home_table = ui.table(columns=columns, rows=[]).classes("w-full")
        
        # Refresh and Export buttons
        with ui.row().classes("q-mt-md"):
            ui.button("🔄 Refresh Now", on_click=self._refresh_home_data).props("color=primary")
            ui.button("📥 Export CSV", on_click=self._export_csv).props("color=secondary")
            ui.label("Next auto-refresh: :55 every hour").classes("text-caption text-grey self-center")

    async def _refresh_home_data(self) -> None:
        """Fetch and display top 10 arbitrage signals."""
        if self.adapter is None:
            ui.notify("Adapter not configured", type="warning")
            return

        try:
            # Fetch data from all enabled exchanges
            cfg = self.manager.load()
            self.adapter.set_symbols(cfg.symbols)
            
            # Try to fetch, but continue with partial data if some exchanges fail
            fetched = await self._fetch_with_fallback(cfg.symbols)
            
            if not fetched:
                # Show demo data if no real data available
                fetched = self._get_demo_data()
                if not fetched:
                    self._home_data = []
                    self._update_home_table([])
                    ui.notify("No data available (network issue)", type="warning")
                    return
            
            # Build metrics DataFrame
            commission_map = {ex.id: ex.effective_commission() for ex in cfg.exchanges}
            raw_rows = [
                {
                    "exchange_id": row.exchange_id,
                    "symbol": row.symbol,
                    "funding_rate": row.funding_rate,
                    "mark_price": row.mark_price,
                    "open_interest": row.open_interest,
                    "volume_24h": row.volume_24h,
                    "commission": commission_map.get(row.exchange_id, 0.0),
                }
                for row in fetched
            ]
            df = pd.DataFrame(raw_rows)
            
            # Calculate metrics and generate signals
            from src.data.pipeline import calculate_metrics, normalize_and_group, validate_raw_data
            df = validate_raw_data(df)
            df = normalize_and_group(df)
            df_metrics = calculate_metrics(df)

            # Generate top 10 signals
            engine = SignalEngine(
                SignalEngineConfig(
                    trade_amount_per_leg=cfg.trade_amount_per_leg,
                    liquidity_threshold=cfg.liquidity_threshold,
                    top_n=10,
                )
            )
            active_ids = [ex.id for ex in cfg.exchanges if ex.enabled]
            all_signals = engine.generate_signals(df_metrics, active_exchange_ids=active_ids)

            # Filter signals: show only if next funding is within 1 hour on any exchange
            filtered_signals = self._filter_by_next_funding(all_signals, hours=1)
            
            # Convert to table rows
            self._home_data = [
                {
                    "symbol": sig.symbol,
                    "long_exchange": sig.leg_long_exchange.upper(),
                    "long_funding": f"{self._format_funding_interval(sig.funding_interval_minutes)}\n{self._format_next_funding(sig.next_funding_long_time)}",
                    "short_exchange": sig.leg_short_exchange.upper(),
                    "short_funding": f"{self._format_funding_interval(sig.funding_interval_minutes)}\n{self._format_next_funding(sig.next_funding_short_time)}",
                    "spread": f"{sig.spread_fund * 100:.4f}%",
                    "net_profit": f"${sig.net_profit:.2f}",
                    "pnl_pct": f"{sig.pnl_pct * 100:.2f}%",
                    "liquidity": f"{sig.liquidity_score:.2f}",
                    "_signal": sig,  # Keep for filtering display
                }
                for sig in filtered_signals
            ]

            self._update_home_table(self._home_data)
            self._update_summary_cards(filtered_signals)
            
            filter_info = f"Showing {len(filtered_signals)} of {len(all_signals)} signals (next funding within 1h)"
            ui.notify(filter_info, type="info" if filtered_signals else "warning")

        except Exception as exc:
            logger.warning("home_refresh_failed", extra={"error": str(exc)})
            # Show demo data on error
            demo_signals = self._generate_demo_signals()
            if demo_signals:
                self._update_home_table(demo_signals)
                ui.notify("Showing demo data (network issue)", type="warning")
            else:
                ui.notify(f"Failed to refresh: {exc}", type="negative")

    def _filter_by_next_funding(self, signals: list[Any], hours: float = 1.0) -> list[Any]:
        """Filter signals to show only those with next funding within specified hours."""
        from datetime import datetime, timezone, timedelta
        
        if not signals:
            return []
        
        now = datetime.now(timezone.utc)
        cutoff = now + timedelta(hours=hours)
        filtered = []
        
        for sig in signals:
            # Check if either long or short side has next funding within cutoff
            next_long = getattr(sig, 'next_funding_long_time', None)
            next_short = getattr(sig, 'next_funding_short_time', None)
            
            # Include if either side has next funding within the time window
            include = False
            if next_long is not None and next_long <= cutoff:
                include = True
            if next_short is not None and next_short <= cutoff:
                include = True
            
            # If neither has valid time, include anyway (for demo/backward compatibility)
            if next_long is None and next_short is None:
                include = True
            
            if include:
                filtered.append(sig)
        
        return filtered

    async def _fetch_with_fallback(self, symbols: list[str]) -> list[Any]:
        """Fetch data with graceful fallback for failed exchanges."""
        if self.adapter is None:
            return []
        
        try:
            return await self.adapter.fetch_all_enabled(symbols)
        except Exception as exc:
            logger.warning("fetch_failed", extra={"error": str(exc)})
            # Try to fetch from individual exchanges
            cfg = self.manager.load()
            results = []
            failed_exchanges = []
            
            for ex in cfg.exchanges:
                if not ex.enabled:
                    continue
                try:
                    ex_data = await self.adapter.fetch_many(ex.id, symbols)
                    results.extend(ex_data)
                except Exception as ex_exc:
                    failed_exchanges.append(ex.id)
                    logger.warning("exchange_fetch_failed", extra={"exchange": ex.id, "error": str(ex_exc)})
            
            if results:
                logger.info("partial_fetch_success", extra={"success": len(results), "failed": failed_exchanges})
                return results
            
            return []

    def _get_demo_data(self) -> list[Any]:
        """Return mock demo data for testing."""
        from src.data.models import NormalizedFundingData
        from datetime import datetime, timedelta, timezone
        
        now = datetime.now(timezone.utc)
        # Different next funding times for different exchanges
        binance_next = now + timedelta(hours=7, minutes=50)
        bybit_next = now + timedelta(hours=7, minutes=45)
        okx_next = now + timedelta(hours=8, minutes=5)
        
        return [
            NormalizedFundingData(
                exchange_id="binance",
                symbol="BTC/USDT",
                funding_rate=0.0002,
                mark_price=67500.0,
                open_interest=5_000_000_000,
                volume_24h=25_000_000_000,
                funding_interval_minutes=480,
                next_funding_time=binance_next,
            ),
            NormalizedFundingData(
                exchange_id="bybit",
                symbol="BTC/USDT",
                funding_rate=0.00005,
                mark_price=67490.0,
                open_interest=3_000_000_000,
                volume_24h=15_000_000_000,
                funding_interval_minutes=480,
                next_funding_time=bybit_next,
            ),
            NormalizedFundingData(
                exchange_id="okx",
                symbol="BTC/USDT",
                funding_rate=0.00012,
                mark_price=67480.0,
                open_interest=2_500_000_000,
                volume_24h=12_000_000_000,
                funding_interval_minutes=480,
                next_funding_time=okx_next,
            ),
            NormalizedFundingData(
                exchange_id="binance",
                symbol="ETH/USDT",
                funding_rate=0.00015,
                mark_price=3500.0,
                open_interest=2_000_000_000,
                volume_24h=10_000_000_000,
                funding_interval_minutes=480,
                next_funding_time=binance_next,
            ),
            NormalizedFundingData(
                exchange_id="bybit",
                symbol="ETH/USDT",
                funding_rate=0.00008,
                mark_price=3495.0,
                open_interest=1_500_000_000,
                volume_24h=8_000_000_000,
                funding_interval_minutes=480,
                next_funding_time=bybit_next,
            ),
            NormalizedFundingData(
                exchange_id="okx",
                symbol="ETH/USDT",
                funding_rate=0.0001,
                mark_price=3492.0,
                open_interest=1_200_000_000,
                volume_24h=7_000_000_000,
                funding_interval_minutes=480,
                next_funding_time=okx_next,
            ),
        ]

    def _generate_demo_signals(self) -> list[dict[str, Any]]:
        """Generate demo table rows for display."""
        return [
            {
                "symbol": "BTC/USDT",
                "long_exchange": "BYBIT",
                "long_funding": "8h\nIn 7h 45m",
                "short_exchange": "BINANCE",
                "short_funding": "8h\nIn 7h 50m",
                "spread": "0.0150%",
                "net_profit": "$2.00",
                "pnl_pct": "1.00%",
                "liquidity": "0.20",
            },
            {
                "symbol": "ETH/USDT",
                "long_exchange": "BYBIT",
                "long_funding": "8h\nIn 7h 45m",
                "short_exchange": "BINANCE",
                "short_funding": "8h\nIn 7h 50m",
                "spread": "0.0070%",
                "net_profit": "$1.00",
                "pnl_pct": "0.50%",
                "liquidity": "0.19",
            },
        ]

    def _update_priority(self, exchange: Any, slot: int, value: str) -> None:
        """Update priority for a specific slot."""
        priority = list(exchange.priority) if exchange.priority else ["rest", "websocket", "web"]
        
        # Ensure priority list is long enough
        while len(priority) <= slot:
            priority.append("rest")
        
        # Update the slot
        priority[slot] = value
        
        # Ensure no duplicates
        seen = set()
        unique_priority = []
        for p in priority:
            if p not in seen:
                seen.add(p)
                unique_priority.append(p)
        
        # Update exchange config
        exchange.priority = unique_priority
        logger.info(f"Updated priority for {exchange.id}: {unique_priority}")
        """Update the home table with new data."""
        if self._home_table is not None:
            self._home_table.rows = rows
            self._home_table.update()

    def _update_summary_cards(self, signals: list[Any]) -> None:
        """Update summary cards with statistics."""
        if not signals:
            self._home_best_pnl.set_text("—")
            self._home_avg_pnl.set_text("—")
            self._home_total_signals.set_text("0")
            return
        
        best_signal = max(signals, key=lambda s: s.net_profit)
        avg_profit = sum(s.net_profit for s in signals) / len(signals)

        self._home_best_pnl.set_text(f"${best_signal.net_profit:.2f}")
        self._home_avg_pnl.set_text(f"${avg_profit:.2f}")
        self._home_total_signals.set_text(str(len(signals)))

    async def _export_csv(self) -> None:
        """Export current home data to CSV."""
        from src.output.csv_exporter import CsvExporter
        
        if not self._home_data:
            ui.notify("No data to export", type="warning")
            return
        
        try:
            # Convert back to ArbitrageSignal objects
            signals = []
            for row in self._home_data:
                sig = row.get("_signal")
                if sig:
                    signals.append(sig)
            
            if not signals:
                ui.notify("No valid signals to export", type="warning")
                return
            
            exporter = CsvExporter()
            path = exporter.export(signals)
            ui.notify(f"Exported to {path.name} (overwrites previous)", type="positive")
        except Exception as exc:
            logger.error("export_failed", extra={"error": str(exc)})
            ui.notify(f"Export failed: {exc}", type="negative")

    @staticmethod
    def _format_funding_interval(minutes: int) -> str:
        """Format funding interval in human-readable format."""
        if minutes >= 60:
            hours = minutes / 60
            if hours == int(hours):
                return f"{int(hours)}h"
            return f"{hours:.1f}h"
        return f"{minutes}m"

    @staticmethod
    def _format_next_funding(dt: datetime | None) -> str:
        """Format next funding time."""
        if dt is None:
            return "---"
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        delta = dt - now
        total_seconds = int(delta.total_seconds())
        
        if total_seconds <= 0:
            return "Now"
        elif total_seconds < 60:
            return f"{total_seconds}s"
        elif total_seconds < 3600:
            minutes = total_seconds // 60
            return f"{minutes}m"
        else:
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            if minutes > 0:
                return f"{hours}h {minutes}m"
            return f"{hours}h"

    def _build_settings_panel(self) -> None:
        ui.label("⚙️ Настройки").classes("text-h5 q-mb-md")

        self._trade_amount_input = ui.number(
            label="Сумма сделки для одной ноги (USDT)",
            value=self.state.trade_amount_per_leg,
            min=1.0,
            step=100.0,
        ).classes("w-full")
        self._trade_amount_input.on(
            "update:model-value",
            lambda e: self._on_trade_amount_changed(e.args),
        )

        ui.separator()
        ui.label(f"Символы: {', '.join(self.state.config.symbols)}").classes("text-caption")
        ui.label("Биржи").classes("text-subtitle1")

        for exchange in self.state.config.exchanges:
            self._build_exchange_row(exchange)

        ui.separator()
        with ui.row().classes("gap-4"):
            ui.button("💾 Save Config", on_click=self._save_config).props("color=primary")
            ui.button("🔄 Test Connections", on_click=self._test_connections).props("color=secondary")

    def _build_symbols_panel(self) -> None:
        ui.label("📊 Управление символами").classes("text-h5 q-mb-md")
        ui.label(
            "Введите тикер монеты (BTC, ETH, SOL и т.д.) — /USDT добавляется автоматически"
        ).classes("text-caption text-grey")

        # Текущие символы
        ui.label("Текущие символы:").classes("text-subtitle2 q-mt-md")
        self._symbols_container = ui.column().classes("w-full gap-2")
        self._refresh_symbols_display()

        # Форма добавления нового символа
        ui.separator()
        ui.label("Добавить новый символ:").classes("text-subtitle2 q-mt-md")
        with ui.row().classes("w-full gap-2"):
            self._new_symbol_input = ui.input(
                label="Тикер монеты",
                placeholder="BTC",
            ).classes("flex-grow")
            ui.button(
                "➕ Добавить",
                on_click=self._add_symbol,
            ).props("color=positive")

    def _build_metrics_panel(self) -> None:
        ui.label("📈 Метрики и диагностика").classes("text-h5 q-mb-md")

        # Кнопки управления
        with ui.row().classes("gap-2 q-mb-md"):
            ui.button("🔄 Обновить", on_click=self._refresh_metrics).props("color=primary")
            ui.button("🗑️ Сбросить", on_click=self._reset_metrics).props("color=negative")

        # Summary карточки
        self._metrics_summary_container = ui.column().classes("w-full gap-2 q-mb-md")
        
        # Детали по биржам
        self._metrics_details_container = ui.column().classes("w-full gap-4")
        self._metrics_details_labels: dict[str, ui.label] = {}

    async def _refresh_metrics(self) -> None:
        """Refresh metrics display."""
        metrics = get_metrics()
        summary = await metrics.get_metrics_summary()
        peak_conc = summary.get("peak_concurrency", {})
        scale_counts = summary.get("scale_events_count", {})

        # Build summary
        self._metrics_summary_container.clear()
        with self._metrics_summary_container:
            if not peak_conc and not scale_counts:
                ui.label("Нет данных метрик. Запустите fetch операций.").classes("text-body1 text-grey")
            else:
                with ui.row().classes("w-full gap-4 flex-wrap"):
                    for ex_id in set(list(peak_conc.keys()) + list(scale_counts.keys())):
                        peak = peak_conc.get(ex_id, 0)
                        events = scale_counts.get(ex_id, 0)
                        with ui.card().classes("flex-grow p-4 min-w-[200px]").style("min-width: 200px;"):
                            ui.label(ex_id.upper()).classes("text-subtitle1")
                            with ui.row().classes("items-center gap-2"):
                                ui.icon("trending_up", size="sm", color="primary")
                                ui.label(f"Peak Concurrency: {peak}").classes("text-body1")
                            with ui.row().classes("items-center gap-2"):
                                ui.icon("arrow_split", size="sm", color="info")
                                ui.label(f"Scale Events: {events}").classes("text-body1")

        # Build details for each exchange
        self._metrics_details_container.clear()
        for ex_id in peak_conc.keys():
            with self._metrics_details_container:
                ui.label(f"Exchange: {ex_id.upper()}").classes("text-subtitle2")
                
                # Scale events table
                scale_events = await metrics.get_scale_events(ex_id, last_n=5)
                with ui.card().classes("w-full"):
                    with ui.row().classes("w-full items-center justify-between p-2"):
                        ui.label("Recent Scale Events").classes("text-caption")
                        if scale_events:
                            ui.label(f"{scale_events[0].direction.upper()} ({scale_events[0].from_value} → {scale_events[0].to_value})").classes("text-caption")
                    
                    if scale_events:
                        with ui.table(columns=[
                            {"name": "timestamp", "label": "Time", "field": "timestamp", "align": "left"},
                            {"name": "direction", "label": "Direction", "field": "direction", "align": "center"},
                            {"name": "change", "label": "Change", "field": "change", "align": "right"},
                        ]).classes("w-full").rows([
                            {
                                "timestamp": time.strftime("%H:%M:%S", time.localtime(e.timestamp)),
                                "direction": e.direction.upper(),
                                "change": f"{e.from_value} → {e.to_value}",
                            }
                            for e in scale_events
                        ]) as table:
                            pass
                    else:
                        ui.label("No scale events").classes("text-caption text-grey p-2")

                # Peak concurrency
                ui.label(f"Peak Concurrency: {peak_conc.get(ex_id, 0)}").classes("text-caption p-2")

    async def _reset_metrics(self) -> None:
        """Reset all metrics."""
        metrics = get_metrics()
        await metrics.reset()
        ui.notify("Метрики сброшены", type="positive")
        await self._refresh_metrics()

    def _build_metrics_summary(self) -> None:
        """Legacy method - kept for compatibility."""
        pass

    def _refresh_symbols_display(self) -> None:
        """Обновить отображение символов в UI."""
        self._symbols_container.clear()
        if not self.state.config.symbols:
            with self._symbols_container:
                ui.label("Символы не добавлены").classes("text-caption text-grey")
            return
        
        for symbol in self.state.config.symbols:
            with self._symbols_container:
                with ui.row().classes("w-full items-center gap-2"):
                    ui.label(f"✓ {symbol}").classes("flex-grow")
                    ui.button(
                        "🗑️",
                        on_click=lambda s=symbol: self._remove_symbol(s),
                    ).props("flat dense color=negative").classes("q-pa-none")

    async def _add_symbol(self) -> None:
        """Добавить новый символ в конфигурацию."""
        ticker = self._new_symbol_input.value.strip().upper()
        if not ticker:
            ui.notify("Введите тикер", type="warning")
            return
        
        # Валидация: только буквы и цифры
        if not ticker.isalnum():
            ui.notify("Используйте только буквы и цифры (например: BTC)", type="warning")
            return
        
        # Автоматически добавляем /USDT
        symbol = f"{ticker}/USDT"
        
        if symbol in self.state.config.symbols:
            ui.notify(f"Символ {symbol} уже добавлен", type="warning")
            return
        
        # Добавить символ
        new_symbols = self.state.config.symbols + [symbol]
        try:
            new_config = self.state.config.model_copy(update={"symbols": new_symbols})
            self.manager.save(new_config)
            self.state.config = new_config
            self._new_symbol_input.set_value("")
            self._refresh_symbols_display()
            ui.notify(f"Символ {symbol} добавлен", type="positive")
        except (OSError, ValueError) as exc:
            logger.exception("Failed to add symbol")
            ui.notify(f"Ошибка: {exc}", type="negative")

    async def _remove_symbol(self, symbol: str) -> None:
        """Удалить символ из конфигурации."""
        new_symbols = [s for s in self.state.config.symbols if s != symbol]
        try:
            new_config = self.state.config.model_copy(update={"symbols": new_symbols})
            self.manager.save(new_config)
            self.state.config = new_config
            self._refresh_symbols_display()
            ui.notify(f"Символ {symbol} удалён", type="positive")
        except (OSError, ValueError) as exc:
            logger.exception("Failed to remove symbol")
            ui.notify(f"Ошибка: {exc}", type="negative")

    def _build_exchange_row(self, exchange: ExchangeConfig) -> None:
        with ui.row().classes("w-full items-center gap-4 q-py-sm"):
            enabled = ui.checkbox("", value=exchange.enabled)
            self._enabled_inputs[exchange.id] = enabled
            ui.label(exchange.name).classes("w-32")
            status = ui.label(self._indicator_for(exchange.id))
            self._status_labels[exchange.id] = status
            
            # Symbol format selector + custom input
            symbol_format = ui.select(
                label="Format",
                value=exchange.symbol_format,
                options=self._known_formats,
            ).classes("w-28")
            self._symbol_format_inputs[exchange.id] = symbol_format
            custom_format = ui.input(
                label="Или свой формат",
                placeholder="например: /PERP или .USDT.P",
                value="",
            ).classes("w-32")
            self._symbol_format_custom_inputs[exchange.id] = custom_format

            # Превью примера преобразования (например: BTC -> BTC/USDT)
            preview = ui.label(self._format_example(exchange.symbol_format)).classes("text-caption")
            self._symbol_format_preview[exchange.id] = preview

            # Обработчики изменения значения селекта и кастомного поля
            def _on_change(_, ex_id=exchange.id):
                self._update_format_preview(ex_id)

            symbol_format.on("update:model-value", _on_change)
            custom_format.on("update:model-value", _on_change)
            
            commission = ui.number(
                label="commission",
                value=exchange.effective_commission(),
                min=0.0,
                max=1.0,
                step=0.01,
                format="%.4f",
            ).classes("w-40")
            self._commission_inputs[exchange.id] = commission

    def _indicator_for(self, exchange_id: str) -> str:
        return self.state.source_indicators.get(exchange_id, "🔴")

    def _update_enabled(self, exchange: Any, value: bool) -> None:
        """Update enabled status for exchange."""
        exchange.enabled = value
        logger.info(f"Updated enabled for {exchange.id}: {value}")

    def _update_api_key(self, exchange: Any, value: str) -> None:
        """Update API key for exchange."""
        if not hasattr(exchange, 'api_key'):
            exchange.api_key = ''
        exchange.api_key = value.strip() if value else ''
        logger.info(f"Updated API key for {exchange.id}")

    def _update_api_secret(self, exchange: Any, value: str) -> None:
        """Update API secret for exchange."""
        if not hasattr(exchange, 'api_secret'):
            exchange.api_secret = ''
        exchange.api_secret = value.strip() if value else ''
        logger.info(f"Updated API secret for {exchange.id}")

    def _update_api_url(self, exchange: Any, value: str) -> None:
        """Update custom API URL for exchange."""
        exchange.api_url = value.strip() if value else None
        logger.info(f"Updated API URL for {exchange.id}: {value}")

    def _update_api_mode(self, exchange: Any, value: str) -> None:
        """Update API mode (public/private) for exchange."""
        if value == "public":
            # Clear credentials for public mode
            exchange.api_key = None
            exchange.api_secret = None
        else:
            # Keep credentials for private mode
            if not hasattr(exchange, 'api_key'):
                exchange.api_key = ''
            if not hasattr(exchange, 'api_secret'):
                exchange.api_secret = ''
        logger.info(f"Updated API mode for {exchange.id}: {value}")

    def _update_market_type(self, exchange: Any, value: str) -> None:
        """Update market type for exchange."""
        exchange.market_type = value
        logger.info(f"Updated market_type for {exchange.id}: {value}")

    def _update_ws_concurrency(self, exchange: Any, value: float) -> None:
        """Update WebSocket concurrency for exchange."""
        exchange.ws_concurrency = int(value)
        logger.info(f"Updated ws_concurrency for {exchange.id}: {value}")

    def _update_ws_timeout(self, exchange: Any, value: float) -> None:
        """Update WebSocket timeout for exchange."""
        exchange.ws_timeout = float(value)
        logger.info(f"Updated ws_timeout for {exchange.id}: {value}")

    def _update_ws_retries(self, exchange: Any, value: float) -> None:
        """Update WebSocket retries for exchange."""
        exchange.ws_retries = int(value)
        logger.info(f"Updated ws_retries for {exchange.id}: {value}")

    def _on_trade_amount_changed(self, value: Any) -> None:
        if value is None:
            return
        amount = float(value)
        if amount < 1.0:
            return
        self.state.set_trade_amount(amount)
        try:
            self.manager.update_trade_amount(amount)
            ui.notify(f"trade_amount_per_leg обновлён: {amount:.2f} USDT", type="positive")
        except (OSError, ValueError) as exc:
            logger.exception("Failed to persist trade amount")
            ui.notify(f"Ошибка сохранения: {exc}", type="negative")

    def _collect_exchanges(self) -> list[ExchangeConfig]:
        updated: list[ExchangeConfig] = []
        for ex in self.state.config.exchanges:
            enabled_box = self._enabled_inputs.get(ex.id)
            commission_box = self._commission_inputs.get(ex.id)
            format_box = self._symbol_format_inputs.get(ex.id)
            custom_box = self._symbol_format_custom_inputs.get(ex.id)
            # Prefer custom user input when provided
            custom_val = None
            if custom_box and getattr(custom_box, "value", None):
                try:
                    custom_val = str(custom_box.value).strip()
                except Exception:
                    custom_val = None

            chosen_format = (
                custom_val
                if custom_val
                else (str(format_box.value) if format_box and format_box.value is not None else ex.symbol_format)
            )

            updated.append(
                ex.model_copy(
                    update={
                        "enabled": bool(enabled_box.value) if enabled_box else ex.enabled,
                        "commission": float(commission_box.value)
                        if commission_box and commission_box.value is not None
                        else ex.effective_commission(),
                        "symbol_format": chosen_format,
                    }
                )
            )
        return updated

    def _format_example(self, fmt: str, ticker: str = "BTC") -> str:
        """Вернуть пример преобразования `ticker` по формату `fmt`.

        Простая логика:
        - если в формате есть placeholder `{T}` или `{ticker}` — заменить
        - если формат начинается с `/` или `-` — добавить после тикера
        - если формат равен `USDT` или просто содержит `USDT` без разделителей — вернуть `BT CUSDT`
        - иначе просто конкатенировать
        """
        if not fmt:
            return ""
        s = str(fmt).strip()
        if not s:
            return ""
        if "{T}" in s or "{ticker}" in s.lower():
            return s.replace("{T}", ticker).replace("{ticker}", ticker)
        if s.startswith("/") or s.startswith("-") or s.startswith("."):
            return f"{ticker}{s}"
        # Если формат содержит USDT и нет разделителей — BTCUSDT
        if "USDT" in s and all(sep not in s for sep in ["/", "-", "."]):
            return f"{ticker}{s}"
        # По умолчанию: добавляем в конец
        return f"{ticker}{s}"

    def _update_format_preview(self, exchange_id: str) -> None:
        """Обновить preview-лейбл для конкретной биржи."""
        format_box = self._symbol_format_inputs.get(exchange_id)
        custom_box = self._symbol_format_custom_inputs.get(exchange_id)
        preview_label = self._symbol_format_preview.get(exchange_id)
        if preview_label is None:
            return
        custom_val = None
        if custom_box and getattr(custom_box, "value", None):
            try:
                custom_val = str(custom_box.value).strip()
            except Exception:
                custom_val = None
        chosen = (
            custom_val
            if custom_val
            else (str(format_box.value) if format_box and format_box.value is not None else "")
        )
        example = self._format_example(chosen)
        preview_label.set_text(f"Пример: {example}")

    async def _save_config(self) -> None:
        try:
            config = self.state.config.model_copy(
                update={
                    "trade_amount_per_leg": float(self._trade_amount_input.value)
                    if self._trade_amount_input
                    else self.state.trade_amount_per_leg,
                    "exchanges": self._collect_exchanges(),
                }
            )
            AppConfig.model_validate(config.model_dump())
            self.manager.save(config)
            self.state.config = config
            ui.notify("Конфигурация сохранена", type="positive")
        except (OSError, ValueError) as exc:
            logger.exception("Save config failed")
            ui.notify(f"Ошибка: {exc}", type="negative")

    async def _test_connections(self) -> None:
        if self.adapter is None:
            ui.notify("FallbackAdapter не подключён", type="warning")
            return
        ui.notify("Проверка подключений...", type="info")
        for ex in self._collect_exchanges():
            if not ex.enabled:
                continue
            try:
                await self.adapter.fetch_many(ex.id, self.state.config.symbols)
                self.state.source_indicators[ex.id] = self.adapter.get_status(ex.id).indicator
            except Exception as exc:
                self.state.source_indicators[ex.id] = "🔴"
                logger.warning("test_connection_failed", extra={"exchange": ex.id, "error": str(exc)})
        self._refresh_status_indicators()
        ui.notify("Проверка завершена", type="positive")

    async def _save_connections(self) -> None:
        """Save connection settings."""
        try:
            self.manager.save()
            ui.notify("Connection settings saved to config/exchanges.yaml", type="positive")
        except Exception as exc:
            logger.exception("Save connections failed")
            ui.notify(f"Error saving: {exc}", type="negative")

    async def _test_connections_all(self) -> None:
        """Test all exchange connections."""
        if self.adapter is None:
            ui.notify("Adapter not configured", type="warning")
            return
        
        ui.notify("Testing connections...", type="info")
        for ex in self.state.config.exchanges:
            if not ex.enabled:
                continue
            try:
                await self.adapter.fetch_many(ex.id, self.state.config.symbols[:1])
                self.state.source_indicators[ex.id] = self.adapter.get_status(ex.id).indicator
            except Exception as exc:
                self.state.source_indicators[ex.id] = "🔴"
                logger.warning("test_connection_failed", extra={"exchange": ex.id, "error": str(exc)})
        
        self._refresh_status_indicators()
        ui.notify("Connection test completed", type="positive")

    def _refresh_status_indicators(self) -> None:
        if self.adapter is not None:
            for ex_id, status in self.adapter.all_statuses().items():
                self.state.source_indicators[ex_id] = status.indicator
        for ex_id, label in self._status_labels.items():
            label.set_text(self._indicator_for(ex_id))

    def update_source_status(self, exchange_id: str, indicator: str) -> None:
        self.state.source_indicators[exchange_id] = indicator
        label = self._status_labels.get(exchange_id)
        if label is not None:
            label.set_text(indicator)


def create_app(
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    adapter: FallbackAdapter | None = None,
) -> AppState:
    """Build NiceGUI pages and return shared AppState."""
    manager = ConfigManager(config_path)
    config = manager.load()
    state = AppState(config=config)

    if adapter is not None:
        for ex_id, status in adapter.all_statuses().items():
            state.source_indicators[ex_id] = status.indicator

    settings = SettingsUI(state, manager, adapter)
    settings.build()
    state.settings_ui = settings
    return state


def run_ui(
    *,
    host: str = "0.0.0.0",
    port: int = 8080,
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    adapter: FallbackAdapter | None = None,
    reload: bool = False,
) -> None:
    """Start NiceGUI server."""
    create_app(config_path=config_path, adapter=adapter)
    ui.run(host=host, port=port, reload=reload, title="Funding Arbitrage Signals")