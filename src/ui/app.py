"""NiceGUI settings interface for Funding Arbitrage Signals Bot."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import pandas as pd
from nicegui import ui

from src.core.signal_engine import SignalEngine, SignalEngineConfig
from src.data.connection_utils import fetch_timeout_seconds
from src.data.exchange_registry import SUPPORTED_EXCHANGES
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import ExchangeConfig
from src.ui.home_settings import (
    DEFAULT_MIN_NET_PROFIT,
    get_home_settings,
    with_home_settings,
)
from src.utils.config_manager import AppConfig, ConfigManager
from src.utils.metrics import get_metrics
from src import __version__ as bot_version

# Setup logging for UI
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

# Add console handler if not present
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setLevel(logging.DEBUG)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s - %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)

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
        self._trade_amount_input: ui.number | None = None
        self._symbols_container: ui.column | None = None
        self._new_symbol_input: ui.input | None = None
        self._home_table: ui.table | None = None
        self._home_data: list[dict[str, Any]] = []
        self._auto_refresh_timer: ui.timer | None = None
        self._selected_exchange_id: str | None = None
        self._logs: list[dict] = []
        # Telegram debounce buffer
        self._tg_pending_logs: list[dict] = []
        self._tg_send_timer: ui.timer | None = None
        # CoinGlass parsing status (not per-exchange)
        self._coinglass_parse_status: dict = {}
        # Connections panel
        self._connections_ui: Any = None
        self._connection_priority_inputs: dict[str, list[ui.select]] = {}
        self._connections_table: ui.table | None = None
        self._edit_dialog: ui.dialog | None = None
        self._add_dialog: ui.dialog | None = None
        self._current_edit_exchange_id: str | None = None
        self._home_refresh_lock = asyncio.Lock()

    def _persist_home_settings(self, **updates: Any) -> None:
        """Save Home tab filter preferences to config.notifications.home."""
        self.state.config = with_home_settings(self.state.config, **updates)
        try:
            self.manager.save(self.state.config)
        except Exception as exc:
            logger.warning(f"Failed to save home settings: {exc}")

    def build(self) -> None:
        ui.label("Funding Arbitrage Signals Bot").classes("text-h4")
        # Собираем известные форматы символов из конфигурации + стандартные шаблоны
        default_formats = ["/USDT", "-USDT", "USDT", ".USDT.P"]
        configured_formats = [
            ex.symbol_format
            for ex in self.state.config.exchanges
            if getattr(ex, "symbol_format", None)
        ]
        self._known_formats = sorted(set(default_formats + configured_formats))
        with ui.tabs().classes("w-full") as tabs:
            home_tab = ui.tab("Home")
            connections_tab = ui.tab("Connections")
            symbols_tab = ui.tab("Symbols")
            notifications_tab = ui.tab("Notifications")
            metrics_tab = ui.tab("Metrics")
            logs_tab = ui.tab("Logs")
        with ui.tab_panels(tabs, value=home_tab).classes("w-full"):
            with ui.tab_panel(home_tab):
                self._build_home_panel()
            with ui.tab_panel(connections_tab):
                self._build_connections_panel()
            with ui.tab_panel(symbols_tab):
                self._build_symbols_panel()
            with ui.tab_panel(notifications_tab):
                self._build_notifications_panel()
            with ui.tab_panel(metrics_tab):
                self._build_metrics_panel()
            with ui.tab_panel(logs_tab):
                self._build_logs_panel()

        # Setup timers and initial refresh
        self._setup_initial_refresh()

    def _build_home_panel(self) -> None:
        """Home tab: Top N arbitrage opportunities by PNL."""
        with ui.row().classes("items-center gap-2"):
            ui.label("📊 Top Arbitrage Opportunities").classes("text-h5")
            ui.label(f"v{bot_version}").classes("text-caption text-grey self-start")

        home_settings = get_home_settings(self.state.config)

        # Settings row with top_n selector
        with ui.row().classes("items-center gap-4 q-mb-md flex-wrap"):
            ui.label("Number of signals:").classes("text-caption text-grey")
            top_n_options = {0: "All", **{i: str(i) for i in range(1, 11)}}
            self._top_n_selector = ui.select(
                options=top_n_options,
                value=self.state.config.top_n_signals,
                label="Top N",
                on_change=self._on_top_n_change,
            ).classes("w-32")
            ui.label("Sort by:").classes("text-caption text-grey")
            self._sort_by_funding = ui.checkbox(
                "Next funding first",
                value=home_settings["sort_by_funding_first"],
                on_change=self._on_sort_change,
            )
            ui.separator().classes("mx-2")
            self._min_pnl_filter = ui.checkbox(
                "PNL > 10 only",
                value=home_settings["min_net_profit"] >= DEFAULT_MIN_NET_PROFIT,
                on_change=self._on_pnl_filter_change,
            ).classes("text-caption")
            ui.separator().classes("mx-2")
            ui.label("Max time to funding:").classes("text-caption text-grey")
            self._funding_time_filter = ui.select(
                options=["All signals", "1h", "4h", "8h"],
                value=home_settings["funding_time_filter"],
                label="Funding",
                on_change=self._on_funding_time_filter_change,
            ).classes("w-48")

        ui.label(
            "Signals ranked by PNL. Sorted by next funding time (within 1h) or PNL."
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

        # Refresh and Export buttons
        with ui.row().classes("q-mb-md"):
            ui.button("🔄 Refresh Now", on_click=self._refresh_home_data).props(
                "color=primary"
            )
            ui.button("📥 Export CSV", on_click=self._export_csv).props(
                "color=secondary"
            )
            ui.label("Next auto-refresh: :55 every hour").classes(
                "text-caption text-grey self-center"
            )

        # Table with arbitrage signals
        columns = [
            {
                "name": "symbol",
                "label": "Symbol",
                "field": "symbol",
                "align": "left",
                "sortable": True,
            },
            {
                "name": "long_exchange",
                "label": "Long (Buy)",
                "field": "long_exchange",
                "align": "center",
                "sortable": True,
            },
            {
                "name": "long_funding_in",
                "label": "Long Funding In",
                "field": "long_funding_in",
                "align": "center",
                "sortable": True,
            },
            {
                "name": "short_exchange",
                "label": "Short (Sell)",
                "field": "short_exchange",
                "align": "center",
                "sortable": True,
            },
            {
                "name": "short_funding_in",
                "label": "Short Funding In",
                "field": "short_funding_in",
                "align": "center",
                "sortable": True,
            },
            {
                "name": "spread",
                "label": "Spread",
                "field": "spread",
                "align": "right",
                "sortable": True,
            },
            {
                "name": "net_profit",
                "label": "Net Profit",
                "field": "net_profit",
                "align": "right",
                "sortable": True,
            },
            {
                "name": "pnl_pct",
                "label": "ROI",
                "field": "pnl_pct",
                "align": "right",
                "sortable": True,
            },
            {
                "name": "liquidity",
                "label": "Liquidity",
                "field": "liquidity",
                "align": "right",
                "sortable": True,
            },
        ]

        self._home_table = ui.table(columns=columns, rows=[]).classes("w-full")

    def _on_top_n_change(self, e) -> None:
        """Handle top_n selection change."""
        raw = e.args if e.args is not None else 10
        value = int(raw) if not isinstance(raw, int) else raw
        self.state.config = self.state.config.model_copy(
            update={"top_n_signals": value}
        )
        try:
            self.manager.save(self.state.config)
        except Exception as exc:
            logger.warning(f"Failed to save top_n: {exc}")
        asyncio.create_task(self._refresh_home_data())

    def _on_sort_change(self, e) -> None:
        """Handle sort by funding change."""
        self._persist_home_settings(
            sort_by_funding_first=self._sort_by_funding.value
        )
        asyncio.create_task(self._refresh_home_data())

    def _on_pnl_filter_change(self, e) -> None:
        """Handle PNL filter checkbox change."""
        min_profit = DEFAULT_MIN_NET_PROFIT if self._min_pnl_filter.value else 0.0
        self._persist_home_settings(min_net_profit=min_profit)
        asyncio.create_task(self._refresh_home_data())

    def _on_funding_time_filter_change(self, e) -> None:
        """Handle funding time filter change."""
        self._persist_home_settings(
            funding_time_filter=self._funding_time_filter.value
        )
        asyncio.create_task(self._refresh_home_data())

    async def _refresh_home_data(self) -> None:
        """Fetch and display top N arbitrage signals."""
        from nicegui import context as ng_context

        async with self._home_refresh_lock:
            await self._refresh_home_data_impl(ng_context)

    async def _refresh_home_data_impl(self, ng_context) -> None:
        try:
            cfg = self.manager.load()
            self.state.config = cfg
            home_settings = get_home_settings(cfg)
            
            # Get symbols using all_symbols property (handles both SymbolConfig and list)
            symbols = cfg.all_symbols if hasattr(cfg, 'all_symbols') and cfg.all_symbols else []
            
            # Fallback to manual list if all_symbols is empty
            if not symbols and hasattr(cfg, 'symbols'):
                if isinstance(cfg.symbols, list):
                    symbols = cfg.symbols
                elif hasattr(cfg.symbols, 'manual'):
                    symbols = cfg.symbols.manual or []
            
            # Final fallback to defaults
            if not symbols:
                symbols = ["BTC/USDT", "ETH/USDT"]

            if self.adapter is None:
                logger.warning("_refresh_home_data: adapter is None, creating from config")
                self.adapter = FallbackAdapter.from_yaml(str(self.manager.path))
                if self.adapter is None:
                    logger.error("_refresh_home_data: failed to create adapter")
                    if ng_context.slot_stack:
                        ui.notify("Adapter not configured", type="warning")
                    self._home_data = []
                    self._update_home_table([])
                    self._update_home_metrics([])
                    return

            self.adapter.set_symbols(symbols)
            fetched = await self._fetch_with_fallback(symbols)
            used_demo_fetch = False

            if not fetched:
                # Fall back to demo data only when no real market data is available
                fetched = self._get_demo_data()
                used_demo_fetch = True
                if ng_context.slot_stack:
                    ui.notify("Showing demo data (no real market data)", type="info")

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
                    "funding_interval_minutes": getattr(
                        row, "funding_interval_minutes", 480
                    ),
                    "next_funding_time": getattr(row, "next_funding_time", None),
                }
                for row in fetched
            ]
            df = pd.DataFrame(raw_rows)

            from src.data.pipeline import (
                calculate_metrics,
                normalize_and_group,
                validate_raw_data,
            )

            df = validate_raw_data(df)
            df = normalize_and_group(df)
            df_metrics = calculate_metrics(df)

            top_n = cfg.top_n_signals
            active_ids = [ex.id for ex in cfg.exchanges if ex.enabled]
            source_status = {
                ex_id: status.indicator
                for ex_id, status in self.adapter.all_statuses().items()
            }
            from src.core.signal_filters import slice_for_display
            from src.core.signal_pipeline import SignalFilterOptions, build_filtered_signals

            filtered_signals = build_filtered_signals(
                df_metrics,
                trade_amount_per_leg=cfg.trade_amount_per_leg,
                liquidity_threshold=cfg.liquidity_threshold,
                active_exchange_ids=active_ids,
                source_status=source_status,
                filter_options=SignalFilterOptions(
                    min_net_profit=home_settings["min_net_profit"],
                    require_positive_pnl=False,
                    funding_time_filter=home_settings["funding_time_filter"],
                    sort_by_funding_first=home_settings["sort_by_funding_first"],
                ),
            )

            if not filtered_signals and self._demo_mode_enabled() and used_demo_fetch:
                if ng_context.slot_stack:
                    ui.notify(
                        "No profitable arbitrage opportunities, showing demo", type="info"
                    )
                filtered_signals = self._generate_realistic_signals(df_metrics)

            if not filtered_signals:
                self._home_data = []
                self._update_home_table([])
                self._update_home_metrics([])
                if ng_context.slot_stack:
                    ui.notify("No profitable arbitrage opportunities", type="info")
                return

            display_signals = slice_for_display(filtered_signals, top_n)

            self._home_data = [
                {
                    "symbol": sig.symbol,
                    "long_exchange": sig.leg_long_exchange.upper(),
                    "long_funding_in": self._format_time_to_funding(
                        sig.next_funding_long_time
                    ),
                    "short_exchange": sig.leg_short_exchange.upper(),
                    "short_funding_in": self._format_time_to_funding(
                        sig.next_funding_short_time
                    ),
                    "spread": f"{sig.spread_fund * 100:.4f}%",
                    "net_profit": f"${sig.net_profit:.2f}",
                    "pnl_pct": f"{sig.pnl_pct:.2f}%",
                    "liquidity": f"{sig.liquidity_score:.2f}",
                    "_signal": sig,
                }
                for sig in display_signals
            ]
            self._update_home_table(self._home_data)
            self._update_home_metrics(self._home_data)
            csv_path = self._persist_home_csv(display_signals)
            alert_result = await self._dispatch_home_telegram(filtered_signals)
            if ng_context.slot_stack:
                msg = f"Data refreshed - {len(self._home_data)} signals"
                if csv_path is not None:
                    msg += f" | CSV: {csv_path.name}"
                if alert_result.get("telegram_sent"):
                    msg += " | Telegram sent"
                ui.notify(msg, type="positive")

        except Exception as e:
            logger.error(f"Failed to refresh home data: {e}")
            if self._demo_mode_enabled():
                demo_rows = self._generate_demo_signals()
                self._update_home_table(demo_rows)
                self._update_home_metrics([])
                if ng_context.slot_stack:
                    ui.notify("Showing demo data (error occurred)", type="warning")
            else:
                if ng_context.slot_stack:
                    ui.notify(f"Error: {str(e)[:50]}", type="negative")

    def _update_home_table(self, data: list[dict]) -> None:
        """Update home table with data."""
        if self._home_table is not None:
            display_data = [
                {k: v for k, v in row.items() if k != "_signal"} for row in data
            ]
            self._home_table.rows = display_data
            self._home_table.update()

    def _update_home_metrics(self, data: list[dict]) -> None:
        """Update summary metrics cards."""
        if not data:
            self._home_best_pnl.set_text("—")
            self._home_avg_pnl.set_text("—")
            self._home_total_signals.set_text("0")
            return

        pnls = [row["_signal"].pnl_pct for row in data if "_signal" in row]
        best = max(pnls) if pnls else 0
        avg = sum(pnls) / len(pnls) if pnls else 0

        self._home_best_pnl.set_text(f"{best:.2f}%")
        self._home_avg_pnl.set_text(f"{avg:.2f}%")
        self._home_total_signals.set_text(str(len(data)))

    def _load_alerts_config(self):
        from src.output.alerts_config import AlertsConfig, load_alerts_config

        return load_alerts_config(Path("config/alerts.yaml"))

    def _persist_home_csv(
        self,
        signals: list[Any],
        *,
        archive: bool = False,
    ) -> Path | None:
        """Write filtered signals via CsvExporter (current.csv or timestamped archive)."""
        from src.output.csv_exporter import CsvExporter

        if not signals:
            return None

        alerts = self._load_alerts_config()
        if not archive and not alerts.csv_enabled:
            return None

        filename = "current.csv"
        if archive:
            filename = f"arbitrage_signals_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        path = CsvExporter(alerts.csv_output_dir, filename=filename).export(signals)
        return path

    async def _dispatch_home_telegram(self, signals: list[Any]) -> dict[str, Any]:
        """Send full filtered list to Telegram only (not logged)."""
        from src.output.telegram_signal_dispatch import dispatch_telegram_signals

        cfg = self.manager.load()
        alerts = self._load_alerts_config()
        return await dispatch_telegram_signals(signals, cfg, alerts)

    def _export_csv(self) -> None:
        """Export displayed signals to timestamped CSV."""
        if not self._home_data:
            ui.notify("No data to export", type="warning")
            return

        display_signals = [
            row["_signal"] for row in self._home_data if "_signal" in row
        ]
        path = self._persist_home_csv(display_signals, archive=True)
        if path is None:
            ui.notify("Export failed", type="negative")
            return
        ui.notify(f"Exported {len(display_signals)} signals to {path}", type="positive")

    async def _fetch_with_fallback(self, symbols: list[str]) -> list[Any]:
        """Fetch data with fallback chain."""
        if self.adapter is None:
            return []
        return await self._do_fetch(symbols)

    async def _do_fetch(self, symbols: list[str]) -> list[Any]:
        """Fetch across all enabled exchanges in parallel (same as orchestrator)."""
        if self.adapter is None:
            return []

        try:
            return await self.adapter.fetch_all_enabled(symbols)
        except Exception as e:
            logger.warning(f"Fetch failed: {e}")
            return []

    def _get_demo_data(self) -> list[Any]:
        """Get demo data for testing."""
        from src.data.models import DataSourceKind, NormalizedFundingData
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        return [
            NormalizedFundingData(
                exchange_id="binance",
                symbol="BTC/USDT",
                funding_rate=0.0001,
                mark_price=65000.0,
                open_interest=500000000,
                volume_24h=2000000000,
                source=DataSourceKind.REST,
                next_funding_time=now + timedelta(hours=7, minutes=50),
            ),
            NormalizedFundingData(
                exchange_id="bybit",
                symbol="BTC/USDT",
                funding_rate=0.00005,
                mark_price=64980.0,
                open_interest=300000000,
                volume_24h=1500000000,
                source=DataSourceKind.REST,
                next_funding_time=now + timedelta(hours=7, minutes=45),
            ),
            NormalizedFundingData(
                exchange_id="binance",
                symbol="ETH/USDT",
                funding_rate=0.00015,
                mark_price=3500.0,
                open_interest=2000000000,
                volume_24h=10000000000,
                source=DataSourceKind.REST,
                next_funding_time=now + timedelta(hours=7, minutes=50),
            ),
            NormalizedFundingData(
                exchange_id="bybit",
                symbol="ETH/USDT",
                funding_rate=0.00008,
                mark_price=3495.0,
                open_interest=1500000000,
                volume_24h=8000000000,
                source=DataSourceKind.REST,
                next_funding_time=now + timedelta(hours=7, minutes=45),
            ),
        ]

    def _format_time_to_funding(self, dt: datetime | None) -> str:
        """Format time to next funding."""
        from src.data.funding_time import format_time_to_funding

        return format_time_to_funding(dt)

    def _demo_mode_enabled(self) -> bool:
        """Return whether the UI may display generated demo signals."""
        configured = self.state.config.notifications.get("demo_mode")
        if configured is not None:
            return bool(configured)
        return os.getenv("FUNDING_BOT_DEMO_MODE", "").lower() in {
            "1",
            "true",
            "yes",
            "on",
        }

    def _coinglass_auto_enabled(self) -> bool:
        """Return whether CoinGlass discovery should run automatically."""
        configured = self.state.config.notifications.get("coinglass_auto_parse")
        if configured is not None:
            return bool(configured)
        value = os.getenv("FUNDING_BOT_COINGLASS_AUTO", "true").lower()
        return value in {"1", "true", "yes", "on"}

    def _generate_realistic_signals(self, df_metrics: pd.DataFrame) -> list[Any]:
        """Generate realistic demo signals based on current market data."""
        from src.core.pnl_calculator import calculate_pnl
        from src.data.models import ArbitrageSignal
        from datetime import datetime, timedelta, timezone

        signals = []
        for symbol, group in df_metrics.groupby("symbol"):
            exchanges = group.to_dict(orient="records")
            if len(exchanges) < 2:
                continue

            # Найти лучшую пару по спреду
            best_pair = None
            best_spread = 0
            for i, leg_a in enumerate(exchanges):
                for leg_b in exchanges[i + 1 :]:
                    spread = abs(
                        float(leg_a["funding_rate"]) - float(leg_b["funding_rate"])
                    )
                    if spread > best_spread:
                        best_spread = spread
                        best_pair = (leg_a, leg_b)

            if best_pair:
                leg_a, leg_b = best_pair
                pnl = calculate_pnl(
                    self.state.config.trade_amount_per_leg,
                    {
                        "exchange_id": leg_a["exchange_id"],
                        "funding_rate": leg_a["funding_rate"],
                        "mark_price": leg_a["mark_price"],
                        "commission": leg_a.get("commission", 0.0),
                    },
                    {
                        "exchange_id": leg_b["exchange_id"],
                        "funding_rate": leg_b["funding_rate"],
                        "mark_price": leg_b["mark_price"],
                        "commission": leg_b.get("commission", 0.0),
                    },
                )

                now = datetime.now(timezone.utc)
                signals.append(
                    ArbitrageSignal(
                        symbol=symbol,
                        leg_long_exchange=pnl["leg_long_exchange"],
                        leg_short_exchange=pnl["leg_short_exchange"],
                        funding_rate_long=pnl["funding_rate_long"],
                        funding_rate_short=pnl["funding_rate_short"],
                        spread_fund=(
                            pnl["spread_fund"] if pnl["spread_fund"] > 0 else 0.0001
                        ),
                        net_profit=max(pnl["net_profit"], 2.0),
                        pnl_pct=max(pnl["pnl_pct"], 0.01),
                        capital=pnl["capital"],
                        total_commissions=pnl["total_commissions"],
                        liquidity_score=min(
                            leg_a.get("liquidity_score", 0.5),
                            leg_b.get("liquidity_score", 0.5),
                        ),
                        source_status={},
                        funding_interval_minutes=480,
                        next_funding_long_time=now + timedelta(hours=7, minutes=50),
                        next_funding_short_time=now + timedelta(hours=7, minutes=55),
                    )
                )

        return signals[:10]

    def _generate_demo_signals(self) -> list[dict[str, Any]]:
        """Generate static demo table rows for display."""
        return [
            {
                "symbol": "BTC/USDT",
                "long_exchange": "BINANCE",
                "long_funding_in": "7h 50m",
                "short_exchange": "BYBIT",
                "short_funding_in": "7h 45m",
                "spread": "0.0150%",
                "net_profit": "$2.00",
                "pnl_pct": "1.00%",
                "liquidity": "0.20",
                "_signal": None,
            },
            {
                "symbol": "ETH/USDT",
                "long_exchange": "BINANCE",
                "long_funding_in": "7h 50m",
                "short_exchange": "BYBIT",
                "short_funding_in": "7h 45m",
                "spread": "0.0070%",
                "net_profit": "$1.00",
                "pnl_pct": "0.50%",
                "liquidity": "0.19",
                "_signal": None,
            },
        ]

    def _update_home_panel(self) -> None:
        """Refresh home panel."""
        asyncio.create_task(self._refresh_home_data())

    async def _refresh_home_data_retry(self) -> None:
        """Retry home data refresh if the first attempt produced empty data."""
        if not self._home_data and self._home_table is not None and not self._home_table.rows:
            logger.info("_refresh_home_data_retry: first attempt empty, retrying...")
            await self._refresh_home_data()

    def _build_symbols_panel(self) -> None:
        """Symbols tab: Manage trading symbols."""
        ui.label("📊 Управление символами").classes("text-h5 q-mb-md")
        ui.label(
            "Введите тикер монеты (BTC, ETH, SOL и т.д.) — /USDT добавляется автоматически"
        ).classes("text-caption text-grey")

        # Форма добавления нового символа
        ui.label("Добавить новый символ:").classes("text-subtitle2 q-mt-md")
        with ui.row().classes("w-full gap-2 q-mb-md"):
            self._new_symbol_input = ui.input(
                label="Тикер монеты",
                placeholder="BTC",
            ).classes("flex-grow")
            ui.button(
                "➕ Добавить",
                on_click=self._add_symbol,
            ).props("color=positive")

        # Кнопка автодобавления
        with ui.row().classes("q-mb-md gap-2"):
            ui.button(
                "🔄 Обновить CoinGlass (auto)",
                on_click=self._manual_coinglass_update,
            ).props("color=info")
            ui.label("Получить свежие символы из CoinGlass FrArbitrage").classes(
                "text-caption text-grey self-center"
            )

        # CoinGlass status
        with ui.row().classes("q-mb-md gap-2 items-center"):
            self._coinglass_last_update = ui.label("Last update: —").classes(
                "text-caption text-grey"
            )

        # Текущие символы
        ui.separator()
        ui.label("Текущие символы:").classes("text-subtitle2 q-mt-md")
        self._symbols_container = ui.column().classes("w-full gap-2")
        self._refresh_symbols_display()

    def _refresh_symbols_display(self) -> None:
        """Обновить отображение символов в UI."""
        if self._symbols_container is None:
            logger.debug("_refresh_symbols_display: container not ready yet")
            return

        try:
            self._symbols_container.clear()
            symbols = (
                self.state.config.all_symbols
                if hasattr(self.state.config, "all_symbols")
                else self.state.config.symbols
            )
            logger.debug(f"_refresh_symbols_display: {len(symbols)} symbols")
            
            if not symbols:
                with self._symbols_container:
                    ui.label("Символы не добавлены").classes("text-caption text-grey")
                return

            for symbol in symbols:
                with self._symbols_container:
                    with ui.row().classes("w-full items-center gap-2"):
                        ui.label(f"✓ {symbol}").classes("flex-grow")
                        ui.button(
                            "🗑️",
                            on_click=lambda s=symbol: self._remove_symbol(s),
                        ).props("flat dense color=negative").classes("q-pa-none")
        except Exception as e:
            logger.error(f"_refresh_symbols_display failed: {e}")

    async def _add_symbol(self) -> None:
        """Добавить новый символ в конфигурацию."""
        if self._new_symbol_input is None:
            return

        ticker = self._new_symbol_input.value.strip().upper()
        if not ticker:
            ui.timer(0.1, lambda: ui.notify("Введите тикер", type="warning"), once=True)
            return

        if not ticker.isalnum():
            ui.timer(
                0.1,
                lambda: ui.notify("Используйте только буквы и цифры", type="warning"),
                once=True,
            )
            return

        symbol = f"{ticker}/USDT"

        if symbol in (
            self.state.config.all_symbols
            if hasattr(self.state.config, "all_symbols")
            else self.state.config.symbols
        ):
            ui.timer(
                0.1,
                lambda s=symbol: ui.notify(f"Символ {s} уже добавлен", type="warning"),
                once=True,
            )
            return

        # Add to manual symbols
        self.state.config = self.state.config.model_copy(
            update={
                "symbols": (
                    self.state.config.symbols.model_copy(
                        update={"manual": self.state.config.symbols.manual + [symbol]}
                    )
                    if hasattr(self.state.config.symbols, "manual")
                    else [symbol]
                )
            }
        )
        try:
            self.manager.save(self.state.config)
            self._new_symbol_input.set_value("")
            self._refresh_symbols_display()
            ui.timer(
                0.1,
                lambda s=symbol: ui.notify(f"Символ {s} добавлен", type="positive"),
                once=True,
            )
        except (OSError, ValueError) as exc:
            logger.exception("Failed to add symbol")
            ui.timer(
                0.1, lambda e=exc: ui.notify(f"Ошибка: {e}", type="negative"), once=True
            )

    async def _remove_symbol(self, symbol: str) -> None:
        """Удалить символ из конфигурации."""
        if hasattr(self.state.config.symbols, "manual"):
            # Remove from manual list
            new_manual = [s for s in self.state.config.symbols.manual if s != symbol]
            self.state.config = self.state.config.model_copy(
                update={
                    "symbols": self.state.config.symbols.model_copy(
                        update={"manual": new_manual}
                    )
                }
            )
        else:
            new_symbols = [s for s in self.state.config.symbols if s != symbol]
            self.state.config = self.state.config.model_copy(
                update={"symbols": new_symbols}
            )
        try:
            self.manager.save(self.state.config)
            self._refresh_symbols_display()
            ui.timer(
                0.1,
                lambda s=symbol: ui.notify(f"Символ {s} удалён", type="positive"),
                once=True,
            )
        except (OSError, ValueError) as exc:
            logger.exception("Failed to remove symbol")
            ui.timer(
                0.1, lambda e=exc: ui.notify(f"Ошибка: {e}", type="negative"), once=True
            )

    async def _manual_coinglass_update(self) -> None:
        """Manually trigger CoinGlass update for auto symbols."""
        ui.timer(
            0.1,
            lambda: ui.notify("Updating CoinGlass symbols...", type="info"),
            once=True,
        )
        await self._run_coinglass_parse()
        ui.timer(
            0.1,
            lambda: ui.notify("CoinGlass update completed", type="positive"),
            once=True,
        )

    async def _auto_add_symbols(self) -> None:
        """Automatically add top 10 symbols by PNL from CoinGlass."""
        try:
            from scripts.add_coinglass_symbols import add_top_symbols_by_pnl

            result = add_top_symbols_by_pnl(
                Path("config/exchanges.yaml"), top_n=10, max_total_symbols=50
            )

            # Reload config
            self.state.config = self.manager.load()
            self._refresh_symbols_display()

            if result.success and result.symbols_added > 0:
                ui.timer(
                    0.1,
                    lambda n=result.symbols_added: ui.notify(
                        f"Added {n} top symbols by PNL", type="positive"
                    ),
                    once=True,
                )
            else:
                msg = result.error_message or "No new symbols to add"
                ui.timer(0.1, lambda: ui.notify(msg, type="info"), once=True)

        except Exception as exc:
            ui.timer(
                0.1,
                lambda e=exc: ui.notify(f"Error: {str(e)[:50]}", type="negative"),
                once=True,
            )

    def _build_notifications_panel(self) -> None:
        """Notifications tab: Telegram and Email configuration."""
        ui.label("🔔 Настройка уведомлений").classes("text-h5 q-mb-md")

        # Telegram settings
        with ui.card().classes("w-full q-mb-md"):
            with ui.row().classes("items-center w-full gap-4"):
                ui.icon("telegram", size="lg", color="primary")
                ui.label("Telegram Notifications").classes("text-h6")

            ui.separator()

            telegram_enabled = self._get_notification_setting("telegram", "enabled")
            self._telegram_enabled_checkbox = ui.checkbox(
                "Enable Telegram notifications", value=telegram_enabled
            ).classes("q-mb-md")
            self._telegram_enabled_checkbox.on(
                "update:model-value", self._save_notification_settings
            )

            # Test Telegram button
            with ui.row().classes("q-mb-md items-center gap-2"):
                ui.button(
                    "📧 Send Test Message",
                    on_click=self._send_test_telegram_message,
                ).props("color=primary dense")
                ui.label("Send a test notification to verify settings").classes(
                    "text-caption text-grey"
                )

            bot_token = self._get_notification_setting("telegram", "bot_token", "")
            self._telegram_bot_token_input = ui.input(
                label="Bot Token",
                placeholder="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
                value=bot_token,
                password=True,
                password_toggle_button=True,
            ).classes("w-full q-mb-md")
            self._telegram_bot_token_input.on(
                "update:model-value", self._save_notification_settings
            )

            chat_id = self._get_notification_setting("telegram", "chat_id", "")
            self._telegram_chat_id_input = ui.number(
                label="Chat ID", value=int(chat_id) if chat_id else None, min=0
            ).classes("w-full q-mb-md")
            self._telegram_chat_id_input.on(
                "update:model-value", self._save_notification_settings
            )

            max_signals = self._get_notification_setting(
                "telegram", "max_signals_per_message", 5
            )
            self._telegram_max_signals_input = ui.number(
                label="Max Signals Per Message", value=max_signals, min=1, max=10
            ).classes("w-full max-w-xs q-mb-md")
            self._telegram_max_signals_input.on(
                "update:model-value", self._save_notification_settings
            )

            # Notification type filters
            ui.label("Notification Types:").classes("text-subtitle2 q-mt-md")
            with ui.row().classes("gap-4 flex-wrap"):
                notify_types = self._get_notification_setting(
                    "telegram", "notify_types", {}
                )
                self._telegram_notify_errors = ui.checkbox(
                    "Errors", value=notify_types.get("errors", True)
                )
                self._telegram_notify_warnings = ui.checkbox(
                    "Warnings", value=notify_types.get("warnings", True)
                )
                self._telegram_notify_connections = ui.checkbox(
                    "Connections", value=notify_types.get("connections", True)
                )
                self._telegram_notify_coinglass = ui.checkbox(
                    "CoinGlass", value=notify_types.get("coinglass", True)
                )
                self._telegram_notify_signals = ui.checkbox(
                    "Signals", value=notify_types.get("signals", True)
                )

            # Attach save handler to all checkboxes
            for checkbox in [
                self._telegram_notify_errors,
                self._telegram_notify_warnings,
                self._telegram_notify_connections,
                self._telegram_notify_coinglass,
                self._telegram_notify_signals,
            ]:
                checkbox.on("update:model-value", self._save_notification_settings)

            with ui.row().classes("items-center gap-2 text-caption text-grey"):
                ui.icon("info", size="sm")
                ui.label(
                    "Get bot token from @BotFather and chat ID from @userinfobot"
                ).classes("")

        # Email settings
        with ui.card().classes("w-full"):
            with ui.row().classes("items-center w-full gap-4"):
                ui.icon("email", size="lg", color="secondary")
                ui.label("Email Notifications").classes("text-h6")

            ui.separator()

            email_enabled = self._get_notification_setting("email", "enabled")
            self._email_enabled_checkbox = ui.checkbox(
                "Enable Email notifications", value=email_enabled
            ).classes("q-mb-md")
            self._email_enabled_checkbox.on(
                "update:model-value", self._save_notification_settings
            )

            smtp_server = self._get_notification_setting(
                "email", "smtp_server", "smtp.gmail.com"
            )
            self._email_smtp_server_input = ui.input(
                label="SMTP Server", placeholder="smtp.gmail.com", value=smtp_server
            ).classes("w-full q-mb-md")
            self._email_smtp_server_input.on(
                "update:model-value", self._save_notification_settings
            )

            smtp_port = self._get_notification_setting("email", "smtp_port", 587)
            self._email_smtp_port_input = ui.number(
                label="SMTP Port", value=smtp_port, min=1, max=65535
            ).classes("w-full max-w-xs q-mb-md")
            self._email_smtp_port_input.on(
                "update:model-value", self._save_notification_settings
            )

            sender_email = self._get_notification_setting("email", "sender_email", "")
            self._email_sender_email_input = ui.input(
                label="Sender Email",
                placeholder="your_email@gmail.com",
                value=sender_email,
            ).classes("w-full q-mb-md")
            self._email_sender_email_input.on(
                "update:model-value", self._save_notification_settings
            )

            sender_password = self._get_notification_setting(
                "email", "sender_password", ""
            )
            self._email_sender_password_input = ui.input(
                label="Sender Password (App Password)",
                placeholder="Your Gmail App Password",
                value=sender_password,
                password=True,
                password_toggle_button=True,
            ).classes("w-full q-mb-md")
            self._email_sender_password_input.on(
                "update:model-value", self._save_notification_settings
            )

            recipient_email = self._get_notification_setting(
                "email", "recipient_email", ""
            )
            self._email_recipient_email_input = ui.input(
                label="Recipient Email",
                placeholder="recipient@example.com",
                value=recipient_email,
            ).classes("w-full q-mb-md")
            self._email_recipient_email_input.on(
                "update:model-value", self._save_notification_settings
            )

            subject_prefix = self._get_notification_setting(
                "email", "subject_prefix", "[Funding Arbitrage]"
            )
            self._email_subject_prefix_input = ui.input(
                label="Subject Prefix",
                placeholder="[Funding Arbitrage]",
                value=subject_prefix,
            ).classes("w-full q-mb-md")
            self._email_subject_prefix_input.on(
                "update:model-value", self._save_notification_settings
            )

            with ui.row().classes("items-center gap-2 text-caption text-grey"):
                ui.icon("info", size="sm")
                ui.label(
                    "For Gmail, use App Password instead of regular password"
                ).classes("")

    def _get_notification_setting(
        self, channel: str, key: str, default: Any = None
    ) -> Any:
        """Get notification setting from config."""
        try:
            cfg = self.manager.load()
            notifications = getattr(cfg, "notifications", {})
            channel_cfg = notifications.get(channel, {})
            if default is None:
                return channel_cfg.get(key, False)
            return channel_cfg.get(key, default)
        except Exception:
            return default if default is not None else False

    def _save_notification_settings(self, e=None) -> None:
        """Save notification settings to config."""
        try:
            cfg = self.manager.load()
            if not hasattr(cfg, "notifications") or cfg.notifications is None:
                cfg.notifications = {}

            # Save Telegram settings
            cfg.notifications["telegram"] = {
                "enabled": (
                    self._telegram_enabled_checkbox.value
                    if hasattr(self, "_telegram_enabled_checkbox")
                    else False
                ),
                "bot_token": (
                    self._telegram_bot_token_input.value
                    if hasattr(self, "_telegram_bot_token_input")
                    else ""
                ),
                "chat_id": (
                    str(self._telegram_chat_id_input.value)
                    if hasattr(self, "_telegram_chat_id_input")
                    and self._telegram_chat_id_input.value
                    else ""
                ),
                "max_signals_per_message": (
                    int(self._telegram_max_signals_input.value)
                    if hasattr(self, "_telegram_max_signals_input")
                    and self._telegram_max_signals_input.value
                    else 5
                ),
                "notify_types": (
                    {
                        "errors": (
                            self._telegram_notify_errors.value
                            if hasattr(self, "_telegram_notify_errors")
                            else True
                        ),
                        "warnings": (
                            self._telegram_notify_warnings.value
                            if hasattr(self, "_telegram_notify_warnings")
                            else True
                        ),
                        "connections": (
                            self._telegram_notify_connections.value
                            if hasattr(self, "_telegram_notify_connections")
                            else True
                        ),
                        "coinglass": (
                            self._telegram_notify_coinglass.value
                            if hasattr(self, "_telegram_notify_coinglass")
                            else True
                        ),
                        "signals": (
                            self._telegram_notify_signals.value
                            if hasattr(self, "_telegram_notify_signals")
                            else True
                        ),
                    }
                    if hasattr(self, "_telegram_notify_errors")
                    else {}
                ),
            }

            # Save Email settings
            cfg.notifications["email"] = {
                "enabled": (
                    self._email_enabled_checkbox.value
                    if hasattr(self, "_email_enabled_checkbox")
                    else False
                ),
                "smtp_server": (
                    self._email_smtp_server_input.value
                    if hasattr(self, "_email_smtp_server_input")
                    else "smtp.gmail.com"
                ),
                "smtp_port": (
                    int(self._email_smtp_port_input.value)
                    if hasattr(self, "_email_smtp_port_input")
                    and self._email_smtp_port_input.value
                    else 587
                ),
                "sender_email": (
                    self._email_sender_email_input.value
                    if hasattr(self, "_email_sender_email_input")
                    else ""
                ),
                "sender_password": (
                    self._email_sender_password_input.value
                    if hasattr(self, "_email_sender_password_input")
                    else ""
                ),
                "recipient_email": (
                    self._email_recipient_email_input.value
                    if hasattr(self, "_email_recipient_email_input")
                    else ""
                ),
                "subject_prefix": (
                    self._email_subject_prefix_input.value
                    if hasattr(self, "_email_subject_prefix_input")
                    else "[Funding Arbitrage]"
                ),
            }

            self.manager.save(cfg)
            ui.timer(
                0.1,
                lambda: ui.notify("Notification settings saved", type="positive"),
                once=True,
            )
        except Exception as exc:
            logger.error(f"Failed to save notification settings: {exc}")
            ui.timer(
                0.1,
                lambda e=exc: ui.notify(
                    f"Failed to save settings: {e}", type="negative"
                ),
                once=True,
            )

    def _send_test_telegram_message(self) -> None:
        """Send a test Telegram notification."""
        try:
            # Load config
            cfg = self.manager.load()
            telegram_cfg = (
                cfg.notifications.get("telegram", {})
                if hasattr(cfg, "notifications")
                else {}
            )

            bot_token = telegram_cfg.get("bot_token", "")
            chat_id = telegram_cfg.get("chat_id", "")

            if not bot_token or not chat_id:
                ui.notify(
                    "Please configure Telegram bot token and chat ID", type="warning"
                )
                return

            # Build test message
            test_message = (
                "🤖 *Funding Arbitrage Bot - Test Message*\n\n"
                "✅ Telegram notifications are working!\n\n"
                f"📅 Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"🔧 Bot: {bot_token[:10]}...\n"
                f"💬 Chat ID: {chat_id}\n\n"
                "_This is a test message to verify your Telegram notification settings._"
            )

            # Send via Telegram API
            import requests

            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            response = requests.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": test_message,
                    "parse_mode": "Markdown",
                },
                timeout=10,
            )

            if response.status_code == 200:
                ui.notify("✅ Test message sent successfully!", type="positive")
                self._log("INFO", "connections", "📧 Test Telegram message sent")
            else:
                error_msg = response.json().get("description", "Unknown error")
                ui.notify(f"❌ Failed to send: {error_msg}", type="negative")
                self._log("ERROR", "connections", f"Telegram test failed: {error_msg}")

        except Exception as exc:
            ui.notify(f"❌ Error: {str(exc)[:50]}", type="negative")
            logger.error(f"Telegram test error: {exc}")

    def _build_metrics_panel(self) -> None:
        """Metrics tab: Performance and diagnostics."""
        ui.label("📈 Метрики и диагностика").classes("text-h5 q-mb-md")

        # Кнопки управления
        with ui.row().classes("gap-2 q-mb-md"):
            ui.button("🔄 Обновить", on_click=self._refresh_metrics).props(
                "color=primary"
            )
            ui.button("🗑️ Сбросить", on_click=self._reset_metrics).props(
                "color=negative"
            )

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
                ui.label("Нет данных метрик. Запустите fetch операций.").classes(
                    "text-body1 text-grey"
                )
            else:
                with ui.row().classes("w-full gap-4 flex-wrap"):
                    for ex_id in set(
                        list(peak_conc.keys()) + list(scale_counts.keys())
                    ):
                        peak = peak_conc.get(ex_id, 0)
                        events = scale_counts.get(ex_id, 0)
                        with ui.card().classes("flex-grow p-4 min-w-[200px]").style(
                            "min-width: 200px;"
                        ):
                            ui.label(ex_id.upper()).classes("text-subtitle1")
                            with ui.row().classes("items-center gap-2"):
                                ui.icon("trending_up", size="sm", color="primary")
                                ui.label(f"Peak Concurrency: {peak}").classes(
                                    "text-body1"
                                )
                            with ui.row().classes("items-center gap-2"):
                                ui.icon("arrow_split", size="sm", color="info")
                                ui.label(f"Scale Events: {events}").classes(
                                    "text-body1"
                                )

        # Build details for each exchange
        self._metrics_details_container.clear()
        for ex_id in peak_conc.keys():
            with self._metrics_details_container:
                ui.label(f"Exchange: {ex_id.upper()}").classes("text-subtitle2")

                scale_events = await metrics.get_scale_events(ex_id, last_n=5)
                with ui.card().classes("w-full"):
                    with ui.row().classes("w-full items-center justify-between p-2"):
                        ui.label("Recent Scale Events").classes("text-caption")
                        if scale_events:
                            ui.label(
                                f"{scale_events[0].direction.upper()} ({scale_events[0].from_value} → {scale_events[0].to_value})"
                            ).classes("text-caption")

                    if scale_events:
                        with ui.table(
                            columns=[
                                {
                                    "name": "timestamp",
                                    "label": "Time",
                                    "field": "timestamp",
                                    "align": "left",
                                },
                                {
                                    "name": "direction",
                                    "label": "Direction",
                                    "field": "direction",
                                    "align": "center",
                                },
                                {
                                    "name": "change",
                                    "label": "Change",
                                    "field": "change",
                                    "align": "right",
                                },
                            ]
                        ).classes("w-full").rows(
                            [
                                {
                                    "timestamp": time.strftime(
                                        "%H:%M:%S", time.localtime(e.timestamp)
                                    ),
                                    "direction": e.direction.upper(),
                                    "change": f"{e.from_value} → {e.to_value}",
                                }
                                for e in scale_events
                            ]
                        ):
                            pass

    async def _reset_metrics(self) -> None:
        """Reset all metrics."""
        metrics = get_metrics()
        await metrics.reset()
        ui.timer(0.1, lambda: ui.notify("Метрики сброшены", type="positive"), once=True)
        await self._refresh_metrics()

    def _build_logs_panel(self) -> None:
        """Logs tab: View and filter application logs."""
        ui.label("📋 Application Logs").classes("text-h5 q-mb-md")

        # Filter controls
        with ui.row().classes("items-center gap-4 q-mb-md flex-wrap"):
            ui.icon("filter_list", color="primary")
            ui.label("Filters:").classes("text-subtitle2")

            self._log_filter_errors = ui.checkbox("Errors", value=True)
            self._log_filter_warnings = ui.checkbox("Warnings", value=True)
            self._log_filter_connections = ui.checkbox("Connections", value=True)
            self._log_filter_symbols = ui.checkbox("Symbols", value=True)
            self._log_filter_signals = ui.checkbox("Arbitrage Signals", value=True)

            ui.separator().classes("mx-4")

            self._log_auto_refresh = ui.checkbox("Auto-refresh (5s)", value=True)
            self._log_auto_refresh.on(
                "update:model-value", self._toggle_log_auto_refresh
            )

            ui.button("🗑️ Clear", on_click=self._clear_logs).props(
                "color=negative dense"
            )
            ui.button("📥 Export", on_click=self._export_logs).props(
                "color=secondary dense"
            )

        # Log statistics
        with ui.row().classes("gap-4 q-mb-md flex-wrap"):
            with ui.card().classes("p-3"):
                ui.icon("error", color="negative", size="sm")
                self._log_count_errors = ui.label("0").classes("text-h6")
                ui.label("Errors").classes("text-caption")

            with ui.card().classes("p-3"):
                ui.icon("warning", color="warning", size="sm")
                self._log_count_warnings = ui.label("0").classes("text-h6")
                ui.label("Warnings").classes("text-caption")

            with ui.card().classes("p-3"):
                ui.icon("info", color="info", size="sm")
                self._log_count_info = ui.label("0").classes("text-h6")
                ui.label("Info").classes("text-caption")

            with ui.card().classes("p-3"):
                ui.icon("sync", color="primary", size="sm")
                self._log_count_total = ui.label("0").classes("text-h6")
                ui.label("Total").classes("text-caption")

        # Log table
        columns = [
            {
                "name": "timestamp",
                "label": "Time",
                "field": "timestamp",
                "align": "left",
                "width": "100px",
            },
            {
                "name": "level",
                "label": "Level",
                "field": "level",
                "align": "center",
                "width": "80px",
            },
            {
                "name": "category",
                "label": "Category",
                "field": "category",
                "align": "left",
                "width": "120px",
            },
            {
                "name": "message",
                "label": "Message",
                "field": "message",
                "align": "left",
                "sortable": True,
            },
        ]

        self._logs_table = ui.table(columns=columns, rows=[]).classes("w-full")
        self._logs_container = ui.card().classes("w-full")

        self._logs: list[dict] = []
        self._log_timer: ui.timer | None = None

        if self._log_auto_refresh.value:
            self._log_timer = ui.timer(5.0, self._refresh_logs, active=True)

    def _log(self, level: str, category: str, message: str) -> None:
        """Add a log entry."""
        from datetime import datetime

        entry = {
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "level": level,
            "category": category,
            "message": message,
        }
        self._logs.insert(0, entry)

        if len(self._logs) > 1000:
            self._logs = self._logs[:1000]

        self._update_logs_display()

        # Add to Telegram debounce buffer
        self._tg_pending_logs.append(entry)
        
        # Start debounce timer if not already running (safe for non-UI context)
        try:
            if self._tg_send_timer is None or not self._tg_send_timer.active:
                self._tg_send_timer = ui.timer(5.0, self._flush_telegram_logs, once=True)
        except RuntimeError:
            # Not in UI context (e.g., tests) — flush will be triggered on next call in UI context
            pass

    def _flush_telegram_logs(self) -> None:
        """Flush pending Telegram logs asynchronously."""
        if not self._tg_pending_logs:
            return

        logs_to_send = list(self._tg_pending_logs)
        self._tg_pending_logs.clear()
        self._tg_send_timer = None
        
        logger.info(f"_flush_telegram_logs: {len(logs_to_send)} logs pending")
        
        # Use ui.timer to run async function in NiceGUI context
        ui.timer(0, lambda: asyncio.create_task(self._send_telegram_batch(logs_to_send)), once=True)

    async def _send_telegram_batch(self, logs: list[dict]) -> None:
        """Send a batch of logs to Telegram with proper error handling."""
        try:
            # Load config to get Telegram settings
            cfg = self.manager.load()
            telegram_cfg = (
                cfg.notifications.get("telegram", {})
                if hasattr(cfg, "notifications")
                else {}
            )
            
            if not telegram_cfg.get("enabled", False):
                logger.info("Telegram: notifications disabled in config")
                return

            bot_token = telegram_cfg.get("bot_token", "")
            chat_id = telegram_cfg.get("chat_id", "")
            
            if not bot_token or not chat_id:
                logger.info("Telegram: bot_token or chat_id missing")
                return
            
            # Get notify_types filters
            notify_types = telegram_cfg.get("notify_types", {})
            logger.info(f"Telegram: notify_types = {notify_types}")
            
            # Build filters from notify_types
            filters = {
                "ERROR": notify_types.get("errors", True),
                "WARNING": notify_types.get("warnings", True),
                "connections": notify_types.get("connections", True),
                "coinglass": notify_types.get("coinglass", True),
                "signals": notify_types.get("signals", True),
            }
            
            logger.info(f"Telegram: built filters = {filters}")
            
            # Check if any filter is enabled
            if not any(filters.values()):
                logger.info("Telegram: all filters disabled, skipping")
                return
            
            # Convert to format expected by send_batched_logs
            telegram_logs = [
                {
                    "level": log["level"],
                    "category": log["category"],
                    "message": log["message"],
                }
                for log in logs
            ]
            
            logger.info(f"Telegram: preparing to send {len(telegram_logs)} logs")
            
            # Import and use TelegramNotifier
            from src.output.telegram_notifier import TelegramNotifier
            
            notifier = TelegramNotifier(bot_token=bot_token, chat_id=chat_id)
            logger.info(f"Telegram: notifier configured = {notifier.is_configured()}")
            
            if notifier.is_configured():
                sent = await notifier.send_batched_logs(telegram_logs, filters)
                logger.info(f"Telegram batch sent: {sent} messages from {len(logs)} logs")
            else:
                logger.info("Telegram: notifier not configured")
                
        except Exception as e:
            logger.error(f"Failed to send Telegram batch: {e}", exc_info=True)

    def _update_logs_display(self) -> None:
        """Update logs table based on filters."""
        if not hasattr(self, "_logs_table") or self._logs_table is None:
            return

        filtered_logs = []
        for log in self._logs:
            level = log["level"]
            category = log["category"]

            show = False
            if level == "ERROR" and self._log_filter_errors.value:
                show = True
            elif level == "WARNING" and self._log_filter_warnings.value:
                show = True
            elif (
                category in ["connections", "api", "exchange"]
                and self._log_filter_connections.value
            ):
                show = True
            elif category in ["symbols"] and self._log_filter_symbols.value:
                show = True
            elif (
                category in ["signals", "arbitrage", "trade"]
                and self._log_filter_signals.value
            ):
                show = True
            elif level == "INFO":
                show = True

            if show:
                filtered_logs.append(log)

        self._logs_table.rows = filtered_logs[:100]
        self._logs_table.update()

        self._update_log_stats()

    def _update_log_stats(self) -> None:
        """Update log statistics."""
        errors = sum(1 for log in self._logs if log["level"] == "ERROR")
        warnings = sum(1 for log in self._logs if log["level"] == "WARNING")

        self._log_count_errors.set_text(str(errors))
        self._log_count_warnings.set_text(str(warnings))
        self._log_count_info.set_text(str(len(self._logs) - errors - warnings))
        self._log_count_total.set_text(str(len(self._logs)))

    def _refresh_logs(self) -> None:
        """Refresh logs display."""
        self._update_logs_display()

    def _toggle_log_auto_refresh(self, value: bool) -> None:
        """Toggle auto-refresh for logs."""
        if self._log_timer is not None:
            self._log_timer.active = value
        else:
            self._log_timer = ui.timer(5.0, self._refresh_logs, active=value)

    def _clear_logs(self) -> None:
        """Clear all logs."""
        self._logs = []
        self._update_logs_display()
        ui.timer(0.1, lambda: ui.notify("Logs cleared", type="positive"), once=True)

    def _export_logs(self) -> None:
        """Export logs to file."""
        from datetime import datetime

        if not self._logs:
            ui.timer(
                0.1, lambda: ui.notify("No logs to export", type="warning"), once=True
            )
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"logs_{timestamp}.txt"

        with open(filename, "w", encoding="utf-8") as f:
            for log in reversed(self._logs):
                f.write(
                    f"[{log['timestamp']}] [{log['level']}] [{log['category']}] {log['message']}\n"
                )

        ui.timer(
            0.1,
            lambda: ui.notify(f"Exported to {filename}", type="positive"),
            once=True,
        )

    def _update_coinglass_status(
        self, success: bool, symbols_added: int, error: str | None
    ) -> None:
        """Update CoinGlass parsing status display."""
        from datetime import datetime

        now = datetime.now()

        if success:
            status_text = (
                f"Last update: {now.strftime('%H:%M:%S')} (+{symbols_added} symbols)"
            )
        else:
            error_msg = error or "Unknown error"
            status_text = f"Last failure: {now.strftime('%H:%M:%S')} - {error_msg}"

        if hasattr(self, "_coinglass_last_update"):
            self._coinglass_last_update.set_text(status_text)

        if hasattr(self, "_coinglass_status_indicator"):
            if success:
                self._coinglass_status_indicator.set_text(
                    f"Status: OK (+{symbols_added} symbols)"
                )
            else:
                self._coinglass_status_indicator.set_text(
                    f"Status: Failed — {error or 'Unknown error'}"
                )

        # Log the update
        self._log("INFO", "coinglass", status_text)

    def _update_coinglass_status_display(self) -> None:
        """Update CoinGlass status display with next parse time."""
        from datetime import datetime, timedelta

        next_parse = datetime.now() + timedelta(seconds=60)
        if hasattr(self, "_coinglass_status"):
            self._coinglass_status.set_text(
                f"Next parse: {next_parse.strftime('%H:%M:%S')}"
            )

    def _update_health_check_status(self) -> None:
        """Update health check status display."""
        from datetime import datetime, timedelta

        next_check = datetime.now() + timedelta(seconds=30)
        if hasattr(self, "_health_check_status"):
            self._health_check_status.set_text(
                f"Next check: {next_check.strftime('%H:%M:%S')}"
            )

    def _setup_initial_refresh(self) -> None:
        """Setup initial refresh when UI is loaded."""
        # Refresh home data after 1.5s (give adapters time to load)
        ui.timer(1.5, lambda: asyncio.create_task(self._refresh_home_data()), once=True)
        # Retry after 5s if first attempt didn't produce data
        ui.timer(5.0, lambda: asyncio.create_task(self._refresh_home_data_retry()), once=True)

        # Setup periodic refresh for connections status (every 5s)
        self._refresh_timer = ui.timer(5.0, self._refresh_connections_status)

        # Setup health check timer (every 60s = 1 minute) - auto run
        self._health_check_timer = ui.timer(
            60.0, lambda: asyncio.create_task(self._health_check_all_connections())
        )

        # CoinGlass discovery is useful for symbols, but should not be a noisy heartbeat.
        if self._coinglass_auto_enabled():
            self._coinglass_parsing_timer = ui.timer(
                1800.0,
                lambda: asyncio.create_task(self._auto_parse_coinglass()),
            )

        # Setup hourly auto-refresh
        self._setup_hourly_auto_refresh()

        # Initial connections status refresh after 2 seconds
        ui.timer(2.0, self._refresh_connections_status, once=True)

        # Run initial health check after 3 seconds to populate status indicators
        ui.timer(
            3.0,
            lambda: asyncio.create_task(self._health_check_all_connections()),
            once=True,
        )

        if self._coinglass_auto_enabled():
            ui.timer(
                5.0,
                lambda: asyncio.create_task(self._auto_parse_coinglass()),
                once=True,
            )

    def _setup_hourly_auto_refresh(self) -> None:
        """Setup timer to refresh data at minute :55 every hour."""
        from datetime import datetime

        def check_and_refresh():
            now = datetime.now()
            if now.minute == 55 and now.second < 30:
                asyncio.create_task(self._refresh_home_data())

        # Check every minute
        self._auto_refresh_timer = ui.timer(60.0, check_and_refresh, active=True)

    def _open_add_dialog(self) -> None:
        """Open add exchange dialog."""
        self._populate_add_dialog()
        self._add_dialog.open()

    def _populate_add_dialog(self) -> None:
        """Reset add dialog."""
        if hasattr(self, "_add_exchange_select"):
            self._add_exchange_select.set_value(None)

    def _save_connections(self) -> None:
        """Save connections."""
        ui.timer(
            0.1, lambda: ui.notify("Connections saved", type="positive"), once=True
        )

    def _build_connections_panel(self) -> None:
        """Connections tab: Configure exchange API credentials and settings."""
        ui.label("🔌 Exchange Connections & Settings").classes("text-h5 q-mb-sm")

        # Compact info tooltip
        with ui.row().classes("items-center gap-2 q-mb-sm"):
            ui.icon("info", color="primary", size="sm")
            ui.label(
                "API keys: Binance/Bybit/OKX/BitGet — включить 'Read' permission"
            ).classes("text-caption text-grey")

        # Trade amount setting
        ui.separator()
        self._trade_amount_input = ui.number(
            label="Сумма сделки для одной ноги (USDT)",
            value=self.state.trade_amount_per_leg,
            min=1.0,
            step=100.0,
        ).classes("w-full max-w-xs q-mb-md")
        self._trade_amount_input.on(
            "update:model-value",
            lambda e: self._on_trade_amount_changed(e.args),
        )

        # Status section
        with ui.row().classes("items-center gap-4 q-mb-sm flex-wrap"):
            with ui.card().classes("p-3"):
                ui.icon("autopause", color="success", size="sm")
                ui.label("Auto health check").classes("text-caption text-green")
                ui.label("(every 60s)").classes("text-caption text-grey")

            with ui.card().classes("p-3"):
                ui.icon("sync", color="info", size="sm")
                ui.label("CoinGlass auto-parse").classes("text-caption text-blue")
                ui.label("(every 30m)").classes("text-caption text-grey")

            self._coinglass_status_indicator = ui.label("Status: —").classes(
                "text-caption q-ml-md"
            )

        # Buttons
        with ui.row().classes("q-mb-sm gap-2 flex-wrap"):
            ui.button("➕ Add Exchange", on_click=self._open_add_dialog).props(
                "color=primary dense"
            )
            ui.button("✏️ Edit", on_click=self._open_edit_dialog_from_table).props(
                "color=info dense"
            )
            ui.button("🗑️ Delete", on_click=self._delete_selected).props(
                "color=negative dense"
            )
            ui.button("🧪 Test All", on_click=self._test_connections_all).props(
                "color=secondary dense"
            )
            ui.button("🔍 Health Check", on_click=self._manual_health_check).props(
                "color=accent dense"
            )
            ui.button("🔄 CoinGlass", on_click=self._manual_coinglass_parse).props(
                "color=info dense"
            )

        # Info label
        with ui.row().classes("q-mb-sm"):
            ui.label("💡 Отметьте чекбокс чтобы выбрать биржу").classes(
                "text-caption text-grey"
            )

        # Exchange connections table with selection
        columns = [
            {
                "name": "status",
                "label": "Status",
                "field": "status",
                "align": "center",
                "width": "60px",
            },
            {
                "name": "exchange",
                "label": "Exchange",
                "field": "exchange",
                "align": "left",
                "sortable": True,
            },
            {
                "name": "api_mode",
                "label": "API",
                "field": "api_mode",
                "align": "center",
                "width": "80px",
            },
            {
                "name": "market_type",
                "label": "Market",
                "field": "market_type",
                "align": "center",
                "width": "80px",
            },
            {
                "name": "priority",
                "label": "Priority",
                "field": "priority",
                "align": "center",
                "sortable": True,
            },
            {
                "name": "ws_concurrency",
                "label": "WS",
                "field": "ws_concurrency",
                "align": "center",
                "width": "60px",
            },
        ]

        # Create table with selection - checkbox in first column
        with ui.card().classes("w-full"):
            self._connections_table = (
                ui.table(columns=columns, rows=[], row_key="id")
                .classes("w-full")
                .props("selection=single")
            )

            # Handle selection event
            self._connections_table.on("selection", self._on_selection_change)

        self._render_connections_table()

        # Create dialogs
        self._build_edit_dialog()
        self._build_add_dialog()

    def _on_selection_change(self, e) -> None:
        """Handle table selection change - called when checkbox is clicked."""
        logger.debug(f"🔍 Selection event received: type={type(e)}, value={e}")

        # NiceGUI table selection returns dict with 'rows' and 'evt' keys
        # evt contains 'selected' array
        selected_rows = []

        if isinstance(e, dict):
            # Try different possible structures
            if "selected" in e:
                selected_rows = e["selected"]
            elif "rows" in e:
                # New format: {'rows': [...], 'evt': {...}}
                selected_rows = e["rows"]
            elif "args" in e:
                args = e["args"]
                if isinstance(args, dict) and "selected" in args:
                    selected_rows = args["selected"]
                elif isinstance(args, list):
                    selected_rows = args
        elif hasattr(e, "args"):
            args = e.args
            if isinstance(args, dict):
                if "selected" in args:
                    selected_rows = args["selected"]
                elif "rows" in args:
                    selected_rows = args["rows"]
            elif isinstance(args, list):
                selected_rows = args

        logger.debug(f"📋 Selected rows: {selected_rows}")

        if selected_rows and len(selected_rows) > 0:
            row = selected_rows[0] if isinstance(selected_rows[0], dict) else {}
            exchange_id = row.get("id")
            self._selected_exchange_id = exchange_id
            logger.info(f"✅ Selected exchange: {self._selected_exchange_id}")
            ui.notify(
                f"Selected: {self._selected_exchange_id.upper()}",
                type="info",
                timeout=800,
            )
        else:
            self._selected_exchange_id = None
            logger.debug("❌ No selection")

    def _build_edit_dialog(self) -> None:
        """Build edit exchange dialog with 4 tabs: GENERAL, API KEYS, WEBSOCKET, SYMBOL & COMMISSION."""
        logger.info("🔨 Building edit dialog...")

        # Create dialog first
        self._edit_dialog = ui.dialog()
        logger.debug(f"Dialog created: {self._edit_dialog}")

        with self._edit_dialog, ui.card().classes("q-pa-md max-w-2xl"):
            ui.label("Edit Exchange").classes("text-h6 q-mb-md")

            # 4 tabs
            with ui.tabs() as tabs:
                self._edit_general_tab = ui.tab("GENERAL")
                self._edit_api_tab = ui.tab("API KEYS")
                self._edit_ws_tab = ui.tab("WEBSOCKET")
                self._edit_symbol_tab = ui.tab("SYMBOL & COMMISSION")

            with ui.tab_panels(tabs, value=self._edit_general_tab).classes(
                "w-full q-mt-md"
            ):
                # Tab 1: GENERAL
                with ui.tab_panel(self._edit_general_tab):
                    self._edit_enabled = ui.checkbox("Enabled").classes("q-mb-md")

                    ui.separator().classes("q-my-md")
                    ui.label("Priority").classes("text-subtitle2")
                    self._edit_priority_1 = ui.select(
                        options=["rest", "websocket", "web"], label="1st"
                    ).classes("w-full q-mb-sm")
                    self._edit_priority_2 = ui.select(
                        options=["rest", "websocket", "web"], label="2nd"
                    ).classes("w-full q-mb-sm")
                    self._edit_priority_3 = ui.select(
                        options=["rest", "websocket", "web"], label="3rd"
                    ).classes("w-full q-mb-md")

                    ui.separator().classes("q-my-md")
                    ui.label("Market Type").classes("text-subtitle2")
                    self._edit_market_type = ui.select(
                        options=["futures", "spot", "swap"], label="Market Type"
                    ).classes("w-full")

                # Tab 2: API KEYS
                with ui.tab_panel(self._edit_api_tab):
                    self._edit_api_mode = ui.select(
                        options=["public", "private"], label="API Mode"
                    ).classes("w-full q-mb-md")
                    self._edit_api_key = ui.input(
                        label="API Key", password=True, password_toggle_button=True
                    ).classes("w-full q-mb-md")
                    self._edit_api_secret = ui.input(
                        label="API Secret", password=True, password_toggle_button=True
                    ).classes("w-full q-mb-md")
                    self._edit_api_passphrase = ui.input(
                        label="API Passphrase (OKX/BitGet)",
                        password=True,
                        password_toggle_button=True,
                    ).classes("w-full q-mb-md")
                    ui.label("API URL (optional)").classes("text-subtitle2 q-mt-md")
                    self._edit_api_url = ui.input(
                        label="Custom API URL", placeholder="https://api.exchange.com"
                    ).classes("w-full")

                # Tab 3: WEBSOCKET
                with ui.tab_panel(self._edit_ws_tab):
                    ui.label("WebSocket Settings").classes("text-subtitle2 q-mb-md")
                    self._edit_ws_concurrency = ui.number(
                        label="Concurrency", min=1, max=50, value=10
                    ).classes("w-full q-mb-md")
                    self._edit_ws_timeout = ui.number(
                        label="Timeout (seconds)",
                        min=1.0,
                        max=30.0,
                        value=10.0,
                        step=0.5,
                    ).classes("w-full q-mb-md")
                    self._edit_ws_retries = ui.number(
                        label="Retries", min=0, max=10, value=3
                    ).classes("w-full")

                # Tab 4: SYMBOL & COMMISSION
                with ui.tab_panel(self._edit_symbol_tab):
                    ui.label("Symbol Format & Commission").classes(
                        "text-subtitle2 q-mb-md"
                    )

                    # Symbol format selector
                    default_formats = ["/USDT", "-USDT", "USDT", ".USDT.P"]
                    self._edit_symbol_format = ui.select(
                        options=default_formats, label="Symbol Format"
                    ).classes("w-full q-mb-md")

                    # Custom format input
                    self._edit_symbol_format_custom = ui.input(
                        label="Или свой формат",
                        placeholder="например: /PERP или .USDT.P",
                    ).classes("w-full q-mb-md")

                    # Preview example
                    self._edit_symbol_preview = ui.label(
                        "Пример: BTC → BTC/USDT"
                    ).classes("text-caption text-grey q-mb-md")

                    ui.separator().classes("q-my-md")

                    # Commission input
                    self._edit_commission = ui.number(
                        label="Trading Commission (maker/taker)",
                        min=0.0,
                        max=0.01,
                        step=0.0001,
                        format="%.4f",
                    ).classes("w-full q-mb-md")
                    ui.label("Example: 0.0002 = 0.02%").classes(
                        "text-caption text-grey"
                    )

            # Dialog buttons
            with ui.row().classes("q-mt-md gap-2"):
                ui.button("Save", on_click=self._save_exchange_edit).props(
                    "color=primary"
                )
                ui.button("Delete", on_click=self._delete_exchange).props(
                    "color=negative"
                )
                ui.button("Cancel", on_click=self._edit_dialog.close).props("flat")

        logger.info("✅ Edit dialog built successfully")

    def _build_add_dialog(self) -> None:
        """Build add exchange dialog."""
        with ui.dialog() as dialog, ui.card().classes("q-pa-md"):
            self._add_dialog = dialog
            ui.label("Add Exchange").classes("text-h6 q-mb-md")

            self._add_exchange_select = ui.select(
                options=sorted(SUPPORTED_EXCHANGES), label="Select Exchange"
            ).classes("w-full q-mb-md")

            with ui.row().classes("gap-2"):
                ui.button("Add", on_click=self._add_exchange).props("color=primary")
                ui.button("Cancel", on_click=dialog.close).props("flat")

    def _add_exchange(self) -> None:
        """Add a new exchange to the config."""
        exchange_id = self._add_exchange_select.value
        if not exchange_id:
            ui.notify("Please select an exchange", type="warning")
            return

        # Check if already exists
        if any(ex.id == exchange_id for ex in self.state.config.exchanges):
            ui.notify(f"Exchange {exchange_id} already exists", type="warning")
            return

        new_exchange = ExchangeConfig(
            id=exchange_id,
            name=exchange_id.capitalize(),
            enabled=True,
            priority=["rest", "websocket", "web"],
            default_commission=0.0002,
            ws_concurrency=10,
            ws_timeout=10.0,
            ws_retries=3,
            market_type="futures",
            symbol_format="/USDT",
        )

        self.state.config.exchanges.append(new_exchange)
        self._add_dialog.close()
        self._render_connections_table()
        ui.notify(f"Exchange {exchange_id} added", type="positive")

    def _populate_edit_dialog(self, ex: Any) -> None:
        """Populate edit dialog with exchange data."""
        # GENERAL tab
        if hasattr(self, "_edit_enabled"):
            self._edit_enabled.set_value(ex.enabled)

        if hasattr(self, "_edit_priority_1") and ex.priority:
            self._edit_priority_1.set_value(
                ex.priority[0] if len(ex.priority) > 0 else "rest"
            )
            self._edit_priority_2.set_value(
                ex.priority[1] if len(ex.priority) > 1 else "websocket"
            )
            self._edit_priority_3.set_value(
                ex.priority[2] if len(ex.priority) > 2 else "web"
            )

        if hasattr(self, "_edit_market_type"):
            self._edit_market_type.set_value(getattr(ex, "market_type", "futures"))

        # API KEYS tab
        has_credentials = bool(
            getattr(ex, "api_key", None) and getattr(ex, "api_secret", None)
        )
        api_mode_value = "private" if has_credentials else "public"

        if hasattr(self, "_edit_api_mode"):
            self._edit_api_mode.set_value(api_mode_value)
        if hasattr(self, "_edit_api_key"):
            self._edit_api_key.set_value(getattr(ex, "api_key", "") or "")
        if hasattr(self, "_edit_api_secret"):
            self._edit_api_secret.set_value(getattr(ex, "api_secret", "") or "")
        if hasattr(self, "_edit_api_passphrase"):
            self._edit_api_passphrase.set_value(getattr(ex, "api_passphrase", "") or "")
        if hasattr(self, "_edit_api_url"):
            self._edit_api_url.set_value(getattr(ex, "api_url", "") or "")

        # WEBSOCKET tab
        if hasattr(self, "_edit_ws_concurrency"):
            self._edit_ws_concurrency.set_value(getattr(ex, "ws_concurrency", 10))
        if hasattr(self, "_edit_ws_timeout"):
            self._edit_ws_timeout.set_value(getattr(ex, "ws_timeout", 10.0))
        if hasattr(self, "_edit_ws_retries"):
            self._edit_ws_retries.set_value(getattr(ex, "ws_retries", 3))

        # SYMBOL & COMMISSION tab
        if hasattr(self, "_edit_symbol_format"):
            self._edit_symbol_format.set_value(getattr(ex, "symbol_format", "/USDT"))
        if hasattr(self, "_edit_symbol_format_custom"):
            self._edit_symbol_format_custom.set_value("")
        if hasattr(self, "_edit_commission"):
            commission = getattr(ex, "commission", None)
            if commission is None:
                commission = getattr(ex, "default_commission", 0.0002)
            self._edit_commission.set_value(commission)

        # Update preview
        self._update_edit_preview()

    def _update_edit_preview(self) -> None:
        """Update symbol format preview in edit dialog."""
        if not hasattr(self, "_edit_symbol_preview") or not hasattr(
            self, "_edit_symbol_format"
        ):
            return

        fmt = self._edit_symbol_format.value or "/USDT"
        custom = getattr(self, "_edit_symbol_format_custom", None)
        if custom and custom.value:
            fmt = custom.value

        # Show example: BTC → BTC/USDT
        example = f"BTC → BTC{fmt}" if fmt.startswith("/") else f"BTC → BTC{fmt}"
        self._edit_symbol_preview.set_text(f"Пример: {example}")

        # Add change listeners
        if hasattr(self, "_edit_symbol_format"):
            self._edit_symbol_format.on(
                "update:model-value", lambda e: self._update_edit_preview()
            )
        if hasattr(self, "_edit_symbol_format_custom"):
            self._edit_symbol_format_custom.on(
                "update:model-value", lambda e: self._update_edit_preview()
            )

    def _save_exchange_edit(self) -> None:
        """Save exchange edit with all settings from 4 tabs."""
        if not self._current_edit_exchange_id:
            ui.notify("No exchange selected", type="warning")
            return

        ex = next(
            (
                e
                for e in self.state.config.exchanges
                if e.id == self._current_edit_exchange_id
            ),
            None,
        )
        if not ex:
            ui.notify("Exchange not found", type="negative")
            return

        # GENERAL tab
        if hasattr(self, "_edit_enabled"):
            ex.enabled = self._edit_enabled.value
        if hasattr(self, "_edit_priority_1"):
            ex.priority = [
                self._edit_priority_1.value or "rest",
                self._edit_priority_2.value or "websocket",
                self._edit_priority_3.value or "web",
            ]
        if hasattr(self, "_edit_market_type"):
            ex.market_type = self._edit_market_type.value or "futures"

        # API KEYS tab
        if hasattr(self, "_edit_api_mode"):
            api_mode = self._edit_api_mode.value or "public"
            if api_mode == "public":
                ex.api_key = None
                ex.api_secret = None
                ex.api_passphrase = None
            else:
                ex.api_key = (
                    self._edit_api_key.value.strip()
                    if hasattr(self, "_edit_api_key")
                    else None
                )
                ex.api_secret = (
                    self._edit_api_secret.value.strip()
                    if hasattr(self, "_edit_api_secret")
                    else None
                )
                ex.api_passphrase = (
                    self._edit_api_passphrase.value.strip()
                    if hasattr(self, "_edit_api_passphrase")
                    else None
                )
        if hasattr(self, "_edit_api_url"):
            ex.api_url = self._edit_api_url.value.strip() or None

        # WEBSOCKET tab
        if (
            hasattr(self, "_edit_ws_concurrency")
            and self._edit_ws_concurrency.value is not None
        ):
            ex.ws_concurrency = int(self._edit_ws_concurrency.value)
        if (
            hasattr(self, "_edit_ws_timeout")
            and self._edit_ws_timeout.value is not None
        ):
            ex.ws_timeout = float(self._edit_ws_timeout.value)
        if (
            hasattr(self, "_edit_ws_retries")
            and self._edit_ws_retries.value is not None
        ):
            ex.ws_retries = int(self._edit_ws_retries.value)

        # SYMBOL & COMMISSION tab
        if (
            hasattr(self, "_edit_symbol_format_custom")
            and self._edit_symbol_format_custom.value
        ):
            ex.symbol_format = self._edit_symbol_format_custom.value.strip()
        elif hasattr(self, "_edit_symbol_format"):
            ex.symbol_format = self._edit_symbol_format.value or "/USDT"

        if (
            hasattr(self, "_edit_commission")
            and self._edit_commission.value is not None
        ):
            ex.commission = float(self._edit_commission.value)
            ex.default_commission = float(self._edit_commission.value)

        # Save config
        try:
            self.manager.save(self.state.config)
            if self.adapter is not None:
                self.adapter.reload_from_config(self.state.config)
            self._edit_dialog.close()
            self._render_connections_table()
            ui.notify(f"Exchange {ex.id} updated", type="positive")
        except Exception as exc:
            logger.error(f"Failed to save exchange edit: {exc}")
            ui.notify(f"Failed to save: {exc}", type="negative")

    def _delete_exchange(self) -> None:
        """Delete exchange (from edit dialog)."""
        if not self._current_edit_exchange_id:
            return

        self.state.config.exchanges = [
            e
            for e in self.state.config.exchanges
            if e.id != self._current_edit_exchange_id
        ]
        self._edit_dialog.close()
        self._render_connections_table()
        ui.notify("Exchange deleted", type="positive")

    def _populate_add_dialog(self) -> None:
        """Reset add dialog."""
        self._add_exchange_select.set_value(None)

    def _render_connections_table(self) -> None:
        """Render exchange connections as a compact table."""
        rows = []
        for ex in self.state.config.exchanges:
            has_credentials = bool(
                getattr(ex, "api_key", None) and getattr(ex, "api_secret", None)
            )
            api_mode = "Private" if has_credentials else "Public"
            market_type = getattr(ex, "market_type", "futures") or "futures"
            priority = " → ".join(ex.priority[:3]) if ex.priority else "rest"
            status = self._indicator_for(ex.id)

            rows.append(
                {
                    "id": ex.id,
                    "exchange": ex.name,
                    "api_mode": api_mode,
                    "market_type": market_type.capitalize(),
                    "priority": priority,
                    "ws_concurrency": ex.ws_concurrency,
                    "status": status,
                }
            )

        # Store rows for later access
        self._connections_table_rows = rows

        # Update table using props
        if self._connections_table is not None:
            self._connections_table._props["rows"] = rows
            self._connections_table.update()

    def _indicator_for(self, exchange_id: str) -> str:
        """Get status indicator for exchange."""
        status = self.state.source_indicators.get(exchange_id, "RED")
        # Map to emoji for display
        emoji_map = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴", "WHITE": "⚪"}
        return emoji_map.get(status, status)

    def _on_trade_amount_changed(self, value: float) -> None:
        """Handle trade amount change."""
        if value is not None and value > 0:
            amount = float(value)
            try:
                config = self.manager.update_trade_amount(amount)
                self.state.config = config
                self.state.set_trade_amount(amount)
                ui.timer(
                    0.1,
                    lambda: ui.notify(
                        f"Trade amount set to {amount} USDT", type="positive"
                    ),
                    once=True,
                )
            except Exception as exc:
                logger.error(f"Failed to save trade amount: {exc}")
                ui.timer(
                    0.1,
                    lambda e=exc: ui.notify(
                        f"Failed to save trade amount: {e}", type="negative"
                    ),
                    once=True,
                )

    def _open_edit_dialog(self, exchange_id: str) -> None:
        """Open edit dialog for a specific exchange."""
        logger.info(f"🚪 Opening edit dialog for: {exchange_id}")

        ex = next((e for e in self.state.config.exchanges if e.id == exchange_id), None)
        if not ex:
            logger.error(f"❌ Exchange {exchange_id} not found")
            ui.notify("Exchange not found", type="negative")
            return

        self._current_edit_exchange_id = exchange_id
        self._populate_edit_dialog(ex)

        # Open dialog
        if self._edit_dialog is not None:
            logger.info(f"✅ Opening dialog for {exchange_id.upper()}")
            self._edit_dialog.open()
            ui.notify(f"✏️ Editing {exchange_id.upper()}", type="info", timeout=1500)
        else:
            logger.error("❌ Edit dialog is None - not initialized")
            ui.notify("❌ Edit dialog not initialized", type="negative")

    def _open_edit_dialog_from_table(self) -> None:
        """Open edit dialog for the selected exchange in table."""
        logger.info(
            f"🔘 EDIT button clicked. Selected ID: {self._selected_exchange_id}"
        )

        if self._selected_exchange_id is None:
            logger.warning("No exchange selected")
            ui.notify(
                "⚠️ Please select an exchange (click checkbox in table)",
                type="warning",
                timeout=2000,
            )
            return

        logger.info(f"📝 Opening edit for: {self._selected_exchange_id}")
        self._open_edit_dialog(self._selected_exchange_id)

    def _save_connections(self) -> None:
        """Save connections."""
        ui.notify("Connections saved", type="positive")

    def _delete_selected(self) -> None:
        """Delete the selected exchange from table."""
        if self._selected_exchange_id is None:
            ui.notify("Please select an exchange to delete", type="warning")
            return

        exchange_id = self._selected_exchange_id

        def do_delete():
            self.state.config.exchanges = [
                e for e in self.state.config.exchanges if e.id != exchange_id
            ]
            self._selected_exchange_id = None
            self._render_connections_table()
            ui.notify(f"Exchange {exchange_id} deleted", type="positive")
            dialog.close()

        with ui.dialog() as dialog:
            with ui.card():
                ui.label(f"Delete exchange {exchange_id}?").classes("text-h6")
                with ui.row().classes("q-mt-md gap-2"):
                    ui.button("Yes", on_click=do_delete).props("color=negative")
                    ui.button("No", on_click=dialog.close).props("flat")

    async def _manual_health_check(self) -> None:
        """Manually trigger health check for all connections."""
        ui.timer(
            0.1, lambda: ui.notify("Running health check...", type="info"), once=True
        )
        self._log("INFO", "connections", "🔍 Manual health check started")
        await self._health_check_all_connections()
        ui.timer(
            0.1, lambda: ui.notify("Health check completed", type="positive"), once=True
        )

    async def _manual_coinglass_parse(self) -> None:
        """Manually trigger CoinGlass parsing."""
        ui.timer(
            0.1,
            lambda: ui.notify("Running CoinGlass parsing...", type="info"),
            once=True,
        )
        await self._auto_parse_coinglass()
        ui.timer(
            0.1,
            lambda: ui.notify("CoinGlass parsing completed", type="positive"),
            once=True,
        )

    async def _auto_parse_coinglass(self) -> None:
        """Automatically parse CoinGlass for symbol discovery."""
        await self._run_coinglass_parse()

    async def _run_coinglass_parse(self) -> None:
        """Run CoinGlass parsing for symbol discovery.

        Note: CoinGlass FrArbitrage page uses JavaScript rendering and blocks
        automated access. Manual symbol management is required.

        TODO: Implement proper CoinGlass scraping when API endpoint is discovered.
        """
        from scripts.coinglass_scraper import parse_coinglass_frarbitrage

        self._log(
            "INFO", "coinglass", "Starting CoinGlass parsing for symbol discovery..."
        )

        try:
            cfg = self.manager.load()
            enabled_exchanges = [ex.id for ex in cfg.exchanges if ex.enabled]

            if len(enabled_exchanges) < 2:
                self._log(
                    "WARNING",
                    "coinglass",
                    "Need at least 2 enabled exchanges for CoinGlass parsing",
                )
                self._update_coinglass_status(
                    False, 0, "Need at least 2 enabled exchanges"
                )
                return

            # Run CoinGlass scraper (async)
            new_symbols = await parse_coinglass_frarbitrage(top_n=15)

            if new_symbols:
                cfg = self.manager.set_auto_symbols(new_symbols)
                self.state.config = cfg

                if self.adapter is not None:
                    updated_symbols = cfg.all_symbols
                    if updated_symbols:
                        self.adapter.set_symbols(updated_symbols)

                # Refresh the symbols panel to show updated auto list
                self._refresh_symbols_display()

                self._log(
                    "INFO",
                    "coinglass",
                    f"CoinGlass parsing successful: {len(new_symbols)} symbols updated",
                )
                self._update_coinglass_status(True, len(new_symbols), None)
            else:
                self._log(
                    "ERROR",
                    "coinglass",
                    "CoinGlass parsing failed: no symbols extracted",
                )
                self._update_coinglass_status(False, 0, "No symbols extracted")

        except Exception as e:
            error_msg = str(e)
            self._log("ERROR", "coinglass", f"CoinGlass parsing error: {error_msg}")
            self._update_coinglass_status(False, 0, error_msg)

    async def _test_connections_all(self) -> None:
        """Test all exchange connections."""
        if self.adapter is None:
            ui.timer(
                0.1,
                lambda: ui.notify("Adapter not configured", type="warning"),
                once=True,
            )
            return

        ui.timer(
            0.1, lambda: ui.notify("Testing connections...", type="info"), once=True
        )
        self._log("INFO", "connections", "Starting connection test for all exchanges")

        cfg = self.manager.load()
        all_symbols = cfg.all_symbols if hasattr(cfg, "all_symbols") else cfg.symbols
        test_symbol = all_symbols[0] if all_symbols else "BTC/USDT"

        for ex in cfg.exchanges:
            if not ex.enabled:
                continue
            timeout = fetch_timeout_seconds(ex)
            try:
                await asyncio.wait_for(
                    self.adapter.fetch_many(ex.id, [test_symbol]),
                    timeout=timeout,
                )
                self.state.source_indicators[ex.id] = self.adapter.get_status(
                    ex.id
                ).indicator
                self._log(
                    "INFO", "connections", f"✅ {ex.id.upper()} connection successful"
                )
            except asyncio.TimeoutError:
                self.state.source_indicators[ex.id] = "RED"
                self._log(
                    "ERROR",
                    "connections",
                    f"❌ {ex.id.upper()} connection timeout ({timeout:.0f}s)",
                )
            except Exception as exc:
                self.state.source_indicators[ex.id] = "RED"
                logger.warning(
                    "test_connection_failed",
                    extra={"exchange": ex.id, "error": str(exc)},
                )
                self._log(
                    "ERROR",
                    "connections",
                    f"❌ {ex.id.upper()} connection failed: {str(exc)[:50]}",
                )

        self._render_connections_table()
        ui.timer(
            0.1,
            lambda: ui.notify("Connection test completed", type="positive"),
            once=True,
        )
        self._log("INFO", "connections", "Connection test completed")

    def _refresh_connections_status(self) -> None:
        """Refresh status indicators in the UI."""
        if self.adapter is None:
            return

        # Update all exchange statuses from adapter
        for ex_id, status in self.adapter.all_statuses().items():
            self.state.source_indicators[ex_id] = status.indicator

        # Re-render table to update status column
        if hasattr(self, "_connections_table") and self._connections_table is not None:
            self._render_connections_table()

    def _refresh_status_indicators(self) -> None:
        """Compatibility hook used by the orchestrator after a cycle."""
        self._refresh_connections_status()

    async def _health_check_all_connections(self) -> None:
        """Health check all enabled exchanges and auto-reconnect if needed."""
        if self.adapter is None:
            return

        cfg = self.manager.load()
        self._log("INFO", "connections", "🔍 Starting health check for all exchanges")

        all_symbols = cfg.all_symbols if hasattr(cfg, "all_symbols") else cfg.symbols
        test_symbol = all_symbols[0] if all_symbols else "BTC/USDT"

        for ex in cfg.exchanges:
            if not ex.enabled:
                continue

            try:
                # Try to fetch with timeout from exchange config
                import asyncio

                timeout = fetch_timeout_seconds(ex)

                await asyncio.wait_for(
                    self.adapter.fetch_many(ex.id, [test_symbol]),
                    timeout=timeout,
                )

                # Success - update status
                self.state.source_indicators[ex.id] = self.adapter.get_status(
                    ex.id
                ).indicator
                self._log(
                    "INFO", "connections", f"✅ {ex.id.upper()} health check passed"
                )

            except asyncio.TimeoutError:
                self._log(
                    "WARNING",
                    "connections",
                    f"⚠️ {ex.id.upper()} connection timeout - attempting reconnect",
                )
                await self._reconnect_exchange(ex.id, test_symbol)

            except Exception as exc:
                self._log(
                    "ERROR",
                    "connections",
                    f"❌ {ex.id.upper()} health check failed: {str(exc)[:80]}",
                )
                self.state.source_indicators[ex.id] = "RED"
                # Attempt reconnect for all exchanges (including BitGet)
                await self._reconnect_exchange(ex.id, test_symbol)

    async def _reconnect_exchange(
        self, exchange_id: str, test_symbol: str = "BTC/USDT"
    ) -> None:
        """Attempt to reconnect to an exchange."""
        try:
            self._log(
                "INFO", "connections", f"🔄 Reconnecting to {exchange_id.upper()}..."
            )

            # Get exchange config
            cfg = self.manager.load()
            ex = next((e for e in cfg.exchanges if e.id == exchange_id), None)
            if not ex:
                self._log("ERROR", "connections", f"Exchange {exchange_id} not found")
                return

            # Try to reinitialize the connection
            if self.adapter is not None:
                cfg = self.manager.load()
                ex = next((e for e in cfg.exchanges if e.id == exchange_id), None)
                timeout = fetch_timeout_seconds(ex) if ex else 10.0
                await asyncio.wait_for(
                    self.adapter.fetch_many(exchange_id, [test_symbol]),
                    timeout=timeout,
                )

                # Success
                self.state.source_indicators[exchange_id] = self.adapter.get_status(
                    exchange_id
                ).indicator
                self._log(
                    "INFO",
                    "connections",
                    f"✅ {exchange_id.upper()} reconnected successfully",
                )

        except asyncio.TimeoutError:
            self._log(
                "ERROR", "connections", f"❌ {exchange_id.upper()} reconnect timeout"
            )
            self.state.source_indicators[exchange_id] = "RED"

        except Exception as exc:
            self._log(
                "ERROR",
                "connections",
                f"❌ {exchange_id.upper()} reconnect failed: {str(exc)[:50]}",
            )
            self.state.source_indicators[exchange_id] = "RED"


def create_app(
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    adapter: FallbackAdapter | None = None,
) -> AppState:
    """Build NiceGUI pages and return shared AppState."""
    manager = ConfigManager(config_path)
    config = manager.load()
    state = AppState(config=config)

    # Create adapter if not provided
    if adapter is None:
        adapter = FallbackAdapter.from_yaml(str(config_path))

    # Initialize source indicators from adapter
    # Note: Statuses will be updated by health check
    for ex_id, status in adapter.all_statuses().items():
        state.source_indicators[ex_id] = status.indicator

    settings = SettingsUI(state, manager, adapter)
    settings.build()
    state.settings_ui = settings

    # Schedule initial health check to populate real statuses
    async def init_health_check():
        await asyncio.sleep(1)  # Wait for UI to be ready
        if hasattr(settings, "_health_check_all_connections"):
            await settings._health_check_all_connections()

    ui.timer(2.0, lambda: asyncio.create_task(init_health_check()), once=True)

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
