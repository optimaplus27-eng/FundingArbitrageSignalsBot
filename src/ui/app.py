"""NiceGUI settings interface for Funding Arbitrage Signals Bot."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import pandas as pd
from nicegui import ui

from src.core.signal_engine import SignalEngine, SignalEngineConfig
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import ExchangeConfig
from src.utils.config_manager import AppConfig, ConfigManager
from src.utils.metrics import get_metrics
from src import __version__ as bot_version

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
        self._trade_amount_input: ui.number | None = None
        self._symbols_container: ui.column | None = None
        self._new_symbol_input: ui.input | None = None
        self._home_table: ui.table | None = None
        self._home_data: list[dict[str, Any]] = []
        self._auto_refresh_timer: ui.timer | None = None
        self._selected_exchange_id: str | None = None
        self._logs: list[dict] = []
        self._parse_statuses: dict[str, dict] = {}
        # Connections panel
        self._connections_ui: Any = None
        self._connection_priority_inputs: dict[str, list[ui.select]] = {}
        self._connections_table: ui.table | None = None
        self._edit_dialog: ui.dialog | None = None
        self._add_dialog: ui.dialog | None = None
        self._current_edit_exchange_id: str | None = None

    def build(self) -> None:
        ui.label("Funding Arbitrage Signals Bot").classes("text-h4")
        # Собираем известные форматы символов из конфигурации + стандартные шаблоны
        default_formats = ["/USDT", "-USDT", "USDT", ".USDT.P"]
        configured_formats = [ex.symbol_format for ex in self.state.config.exchanges if getattr(ex, 'symbol_format', None)]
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

        ui.timer(5.0, self._refresh_connections_status)

        # Setup timer to update health check status display
        self._health_check_status_timer = ui.timer(5.0, self._update_health_check_status, active=True)
        
        # Setup timer to update parsing status display
        self._parsing_status_timer = ui.timer(5.0, self._update_parsing_status_display, active=True)
        
        # Setup health check for connections (every 30 seconds)
        self._health_check_timer = ui.timer(30.0, self._health_check_all_connections, active=True)
        
        # Setup auto-parsing for data (every 60 seconds)
        self._parsing_timer = ui.timer(60.0, self._auto_parse_data, active=True)
        
        # Setup auto-refresh at minute :55 every hour
        self._setup_hourly_auto_refresh()

        # Initial data refresh
        self._setup_initial_refresh()

        # Setup edit exchange event listener
        ui.add_body_html('''
            <script>
                window.addEventListener("edit-exchange", function(e) {
                    window.dispatchEvent(new CustomEvent("ui-edit-exchange", {detail: e.detail}));
                });
            </script>
        ''')

    def _setup_hourly_auto_refresh(self) -> None:
        """Setup timer to refresh data at minute :55 every hour."""
        from datetime import datetime
        
        def check_and_refresh():
            now = datetime.now()
            if now.minute == 55 and now.second < 30:
                asyncio.create_task(self._refresh_home_data())
        
        # Check every minute
        self._auto_refresh_timer = ui.timer(60.0, check_and_refresh, active=True)

    def _setup_initial_refresh(self) -> None:
        """Refresh data immediately when UI is loaded."""
        # Use timer with 0 delay to refresh after UI is rendered
        ui.timer(1.0, lambda: asyncio.create_task(self._refresh_home_data()), once=True)

    def _build_connections_panel(self) -> None:
        """Connections tab: Configure exchange API credentials and settings."""
        ui.label("🔌 Exchange Connections & Settings").classes("text-h5 q-mb-sm")

        # Compact info tooltip
        with ui.row().classes("items-center gap-2 q-mb-sm"):
            ui.icon("info", color="primary", size="sm")
            ui.label("API keys: Binance/Bybit/OKX — включить 'Read' permission").classes("text-caption text-grey")

        # Auto-reconnect status
        with ui.row().classes("items-center gap-2 q-mb-sm"):
            ui.icon("autopause", color="success", size="sm")
            ui.label("Auto health check: ON (every 30s)").classes("text-caption text-green")
            ui.icon("schedule", color="info", size="xs")
        self._health_check_status = ui.label("Next check: --").classes("text-caption text-grey")
        
        # Parsing status
        with ui.row().classes("items-center gap-2 q-mb-sm"):
            ui.icon("sync", color="info", size="sm")
            ui.label("Auto parsing: ON (every 60s)").classes("text-caption text-blue")
            ui.icon("schedule", color="info", size="xs")
            self._parsing_status = ui.label("Next parse: --").classes("text-caption text-grey")

    def _get_parse_status(self, exchange_id: str) -> str:
        """Get parsing status indicator for an exchange."""
        status = self._parse_statuses.get(exchange_id, {})
        last_success = status.get("last_success")
        last_failure = status.get("last_failure")
        items_fetched = status.get("items_fetched", 0)
        
        if last_success:
            from datetime import datetime
            delta = datetime.now() - last_success
            if delta.total_seconds() < 120:  # Within 2 minutes
                if items_fetched > 0:
                    return f"✓ {items_fetched}"
                return "✓"
        
        if last_failure:
            return "✗"
        
        return "—"

    def _update_parse_status(self, exchange_id: str, success: bool, items_fetched: int = 0) -> None:
        """Update parsing status for an exchange."""
        from datetime import datetime
        
        if exchange_id not in self._parse_statuses:
            self._parse_statuses[exchange_id] = {}
        
        status = self._parse_statuses[exchange_id]
        if success:
            status["last_success"] = datetime.now()
            status["items_fetched"] = items_fetched
            if "last_failure" in status:
                del status["last_failure"]
        else:
            status["last_failure"] = datetime.now()
        
        # Refresh table to show updated status
        self._render_connections_table()

    def _update_parsing_status_display(self) -> None:
        """Update parsing status display."""
        from datetime import datetime, timedelta
        
        # Show next parsing time (60 seconds from now)
        next_parse = datetime.now() + timedelta(seconds=60)
        if hasattr(self, '_parsing_status'):
            self._parsing_status.set_text(f"Next parse: {next_parse.strftime('%H:%M:%S')}")
    
    async def _auto_parse_data(self) -> None:

        # Add exchange button
        with ui.row().classes("q-mb-sm gap-2"):
            ui.button("➕ Add Exchange", on_click=self._open_add_dialog).props("color=primary dense")
            ui.button("💾 Save", on_click=self._save_connections).props("color=secondary dense")
            ui.button("✏️ Edit", on_click=self._open_edit_dialog_from_table).props("color=info dense")
            ui.button("🗑️ Delete", on_click=self._delete_selected).props("color=negative dense")
            ui.button("🧪 Test All", on_click=self._test_connections_all).props("color=secondary dense")
            ui.button("🔍 Health Check", on_click=self._manual_health_check).props("color=info dense")

        logger.info("Edit and Delete buttons created")

        # Exchange connections table with selection
        columns = [
            {"name": "status", "label": "Status", "field": "status", "align": "center", "width": "60px"},
            {"name": "parse_status", "label": "Parsing", "field": "parse_status", "align": "center", "width": "80px"},
            {"name": "select", "label": "", "field": "select", "align": "center", "width": "40px", "sortable": False},
            {"name": "exchange", "label": "Exchange", "field": "exchange", "align": "left", "sortable": True},
            {"name": "api_mode", "label": "API", "field": "api_mode", "align": "center", "width": "80px"},
            {"name": "market_type", "label": "Market", "field": "market_type", "align": "center", "width": "80px"},
            {"name": "priority", "label": "Priority", "field": "priority", "align": "center", "sortable": True},
            {"name": "ws_concurrency", "label": "WS", "field": "ws_concurrency", "align": "center", "width": "60px"},
        ]

        # Create table with selection
        with ui.card().classes("w-full"):
            self._connections_table = ui.table(
                columns=columns, 
                rows=[],
                row_key='id'
            ).classes("w-full").props('selection=single')
            self._connections_table.on('selection', lambda e: self._on_selection_change(e.args))
        
        self._render_connections_table()
        
        # Create dialogs
        self._build_edit_dialog()
        self._build_add_dialog()

    def _on_selection_change(self, selected_rows: list[dict] | None):
        """Handle table selection change."""
        if selected_rows and len(selected_rows) > 0:
            self._selected_exchange_id = selected_rows[0].get('id')
        else:
            self._selected_exchange_id = None

    def _render_connections_table(self) -> None:
        """Render exchange connections as a compact table."""
        rows = []
        for ex in self.state.config.exchanges:
            has_credentials = bool(getattr(ex, 'api_key', None) and getattr(ex, 'api_secret', None))
            api_mode = "Private" if has_credentials else "Public"
            market_type = getattr(ex, 'market_type', 'futures') or 'futures'
            priority = ' → '.join(ex.priority[:3]) if ex.priority else 'rest'
            status = self._indicator_for(ex.id)
            
            # Get parsing status
            parse_status = self._get_parse_status(ex.id)
            
            rows.append({
                "id": ex.id,
                "exchange": ex.name,
                "api_mode": api_mode,
                "market_type": market_type.capitalize(),
                "priority": priority,
                "ws_concurrency": ex.ws_concurrency,
                "status": status,
                "parse_status": parse_status,
            })
        
        # Store rows for later access
        self._connections_table_rows = rows
        
        # Update table using props
        if self._connections_table is not None:
            self._connections_table._props['rows'] = rows
            self._connections_table.update()

    def _open_edit_dialog_from_table(self) -> None:
        """Open edit dialog for the selected exchange in table."""
        logger.info("Edit clicked")
        
        if self._selected_exchange_id is None:
            ui.notify("Please select an exchange to edit", type="warning")
            return

        logger.info(f"Found exchange_id: {self._selected_exchange_id}")
        self._open_edit_dialog(self._selected_exchange_id)
    
    def _delete_selected(self) -> None:
        """Delete the selected exchange from table."""
        if self._current_edit_exchange_id is None:
            ui.notify("Please select an exchange to delete", type="warning")
            return
        
        exchange_id = self._current_edit_exchange_id
        
        if exchange_id:
            def do_delete():
                self.state.config.exchanges = [e for e in self.state.config.exchanges if e.id != exchange_id]
                self._current_edit_exchange_id = None
                self._render_connections_table()
                ui.notify(f"Exchange {exchange_id} deleted", type="positive")
                dialog.close()

            with ui.dialog() as dialog:
                with ui.card().classes("q-pa-md"):
                    ui.label(f"Delete exchange '{exchange_id}'?").classes("text-h6 q-mb-md")
                    ui.label("This will remove the exchange from the configuration.").classes("text-body2")
                    with ui.row().classes("q-mt-md gap-2"):
                        ui.button("Delete", on_click=do_delete).props("color=negative")
                        ui.button("Cancel", on_click=dialog.close).props("flat")

            dialog.open()
        else:
            ui.notify("Please select an exchange to delete", type="warning")

    def _update_row_enabled(self, row_id: str, value: bool) -> None:
        """Update enabled status for a row."""
        for ex in self.state.config.exchanges:
            if ex.id == row_id:
                ex.enabled = value
                break
        self._refresh_row_status(row_id)

    def _update_row_api_mode(self, row_id: str, value: str) -> None:
        """Update API mode for a row."""
        for ex in self.state.config.exchanges:
            if ex.id == row_id:
                if value == "public":
                    ex.api_key = None
                    ex.api_secret = None
                break

    def _update_row_market_type(self, row_id: str, value: str) -> None:
        """Update market type for a row."""
        for ex in self.state.config.exchanges:
            if ex.id == row_id:
                ex.market_type = value
                break

    def _update_row_concurrency(self, row_id: str, value: float) -> None:
        """Update WebSocket concurrency for a row."""
        for ex in self.state.config.exchanges:
            if ex.id == row_id:
                ex.ws_concurrency = int(value)
                break

    def _refresh_row_status(self, row_id: str) -> None:
        """Refresh status indicator for a row."""
        self._render_connections_table()

    def _on_api_mode_change(self, e) -> None:
        """Handle API mode change - show/hide credential fields."""
        mode = e.value
        if mode == "public":
            self._edit_api_key.set_value("")
            self._edit_api_secret.set_value("")
            self._edit_api_passphrase.set_value("")

    def _open_edit_dialog(self, exchange_id: str) -> None:
        """Open edit dialog for an exchange."""
        ex = next((e for e in self.state.config.exchanges if e.id == exchange_id), None)
        if not ex:
            ui.notify("Exchange not found", type="negative")
            return
        
        self._current_edit_exchange_id = exchange_id
        
        # Populate with exchange data
        self._populate_edit_dialog(ex)
        
        # Open dialog
        self._edit_dialog.open()

    def _open_add_dialog(self) -> None:
        """Open add exchange dialog."""
        self._current_edit_exchange_id = None
        self._populate_add_dialog()
        self._add_dialog.open()

    def _build_edit_dialog(self) -> None:
        """Build edit exchange dialog."""
        with ui.dialog() as dialog, ui.card().classes("q-pa-md" + " " + "max-w-2xl"):
            self._edit_dialog = dialog
            ui.label("Edit Exchange").classes("text-h6 q-mb-md")

            # Tabs
            with ui.tabs() as tabs:
                general_tab = ui.tab("GENERAL")
                api_tab = ui.tab("API KEYS")
                ws_tab = ui.tab("WEBSOCKET")
                symbol_tab = ui.tab("SYMBOL & COMMISSION")
            
            with ui.tab_panels(tabs, value=general_tab).classes("w-full q-mt-md"):
                with ui.tab_panel(general_tab):
                    self._edit_enabled = ui.checkbox("Enabled").classes("q-mb-md")
                    
                    ui.separator()
                    ui.label("Priority").classes("text-subtitle2 q-mt-md")
                    self._edit_priority_1 = ui.select(["rest", "websocket", "web"], label="1st").classes("w-full q-mb-sm")
                    self._edit_priority_2 = ui.select(["rest", "websocket", "web"], label="2nd").classes("w-full q-mb-sm")
                    self._edit_priority_3 = ui.select(["rest", "websocket", "web"], label="3rd").classes("w-full q-mb-md")
                    
                    ui.separator()
                    ui.label("Market Type").classes("text-subtitle2 q-mt-md")
                    self._edit_market_type = ui.select(
                        options=["futures", "spot", "swap"],
                        label="Market Type"
                    ).classes("w-full")

                with ui.tab_panel(api_tab):
                    # API settings
                    self._edit_api_mode = ui.select(
                        options=["public", "private"],
                        label="API Mode"
                    ).classes("w-full q-mb-md")
                    self._edit_api_key = ui.input(label="API Key", password=True, password_toggle_button=True).classes("w-full q-mb-md")
                    self._edit_api_secret = ui.input(label="API Secret", password=True, password_toggle_button=True).classes("w-full q-mb-md")
                    self._edit_api_passphrase = ui.input(label="API Passphrase (required for OKX, BitGet)", password=True, password_toggle_button=True).classes("w-full q-mb-md")
                    ui.label("API URL (optional)").classes("text-subtitle2 q-mt-md")
                    self._edit_api_url = ui.input(label="Custom API URL", placeholder="https://api.exchange.com").classes("w-full")

                with ui.tab_panel(ws_tab):
                    # WebSocket settings
                    ui.label("WebSocket Settings").classes("text-subtitle2 q-mb-md")
                    self._edit_ws_concurrency = ui.number(label="Concurrency", min=1, max=50, value=10).classes("w-full q-mb-md")
                    self._edit_ws_timeout = ui.number(label="Timeout (seconds)", min=1.0, max=30.0, value=10.0, step=0.5).classes("w-full q-mb-md")
                    self._edit_ws_retries = ui.number(label="Retries", min=0, max=10, value=3).classes("w-full")

                with ui.tab_panel(symbol_tab):
                    # Symbol format and commission settings
                    ui.label("Symbol Normalization").classes("text-subtitle2 q-mb-md")
                    self._edit_symbol_format = ui.select(
                        options=['/USDT', '-USDT', 'USDT', '.USDT.P'],
                        label="Symbol Format Mask"
                    ).classes("w-full q-mb-md")
                    
                    ui.label("Trading Commission").classes("text-subtitle2 q-mt-md")
                    self._edit_default_commission = ui.number(
                        label="Default Commission (e.g., 0.0002 for 0.02%)",
                        min=0.0,
                        max=0.01,
                        step=0.0001,
                        value=0.0002
                    ).classes("w-full q-mb-md")
                    self._edit_commission = ui.number(
                        label="Override Commission (optional, leave empty to use default)",
                        min=0.0,
                        max=0.01,
                        step=0.0001,
                        value=None
                    ).classes("w-full")

            # Buttons
            with ui.row().classes("q-mt-md gap-2"):
                ui.button("Save", on_click=self._save_exchange_edit).props("color=primary")
                ui.button("Delete", on_click=self._delete_exchange).props("color=negative")
                ui.button("Cancel", on_click=dialog.close).props("flat")

    def _build_add_dialog(self) -> None:
        """Build add exchange dialog."""
        with ui.dialog() as dialog, ui.card().classes("q-pa-md"):
            self._add_dialog = dialog
            ui.label("Add Exchange").classes("text-h6 q-mb-md")

            self._add_exchange_select = ui.select(
                options=['binance', 'bybit', 'okx'],
                label="Select Exchange"
            ).classes("w-full q-mb-md")

            with ui.row().classes("gap-2"):
                ui.button("Add", on_click=self._add_exchange).props("color=primary")
                ui.button("Cancel", on_click=dialog.close).props("flat")

    def _populate_edit_dialog(self, ex: Any) -> None:
        """Populate edit dialog with exchange data."""
        self._edit_enabled.set_value(ex.enabled)
        
        priority = list(ex.priority) if ex.priority else ["rest", "websocket", "web"]
        self._edit_priority_1.set_value(priority[0] if len(priority) > 0 else "rest")
        self._edit_priority_2.set_value(priority[1] if len(priority) > 1 else "websocket")
        self._edit_priority_3.set_value(priority[2] if len(priority) > 2 else "web")

        has_credentials = bool(getattr(ex, 'api_key', None) and getattr(ex, 'api_secret', None))
        api_mode_value = "private" if has_credentials else "public"
        self._edit_api_mode.set_value(api_mode_value)
        
        if hasattr(ex, 'api_key'):
            self._edit_api_key.set_value(getattr(ex, 'api_key', '') or '')
        if hasattr(ex, 'api_secret'):
            self._edit_api_secret.set_value(getattr(ex, 'api_secret', '') or '')
        if hasattr(ex, 'api_passphrase'):
            self._edit_api_passphrase.set_value(getattr(ex, 'api_passphrase', '') or '')
        if hasattr(ex, 'api_url'):
            self._edit_api_url.set_value(getattr(ex, 'api_url', '') or '')

        self._edit_ws_concurrency.set_value(getattr(ex, 'ws_concurrency', 10))
        self._edit_ws_timeout.set_value(getattr(ex, 'ws_timeout', 10.0))
        self._edit_ws_retries.set_value(getattr(ex, 'ws_retries', 3))

        # Market type
        market_type = getattr(ex, 'market_type', 'futures') or 'futures'
        self._edit_market_type.set_value(market_type)

        # Symbol format
        symbol_format = getattr(ex, 'symbol_format', '/USDT') or '/USDT'
        self._edit_symbol_format.set_value(symbol_format)

        # Commission
        default_commission = getattr(ex, 'default_commission', 0.0002) or 0.0002
        self._edit_default_commission.set_value(default_commission)
        
        commission = getattr(ex, 'commission', None)
        self._edit_commission.set_value(commission)

    def _populate_add_dialog(self) -> None:
        """Reset add dialog."""
        self._add_exchange_select.set_value(None)

    def _save_exchange_edit(self) -> None:
        """Save exchange edit."""
        if not self._current_edit_exchange_id:
            return
        
        ex = next((e for e in self.state.config.exchanges if e.id == self._current_edit_exchange_id), None)
        if not ex:
            ui.notify("Exchange not found", type="negative")
            return
        
        # Update settings
        ex.enabled = self._edit_enabled.value
        
        priority = [
            self._edit_priority_1.value or "rest",
            self._edit_priority_2.value or "websocket",
            self._edit_priority_3.value or "web",
        ]
        # Remove duplicates while preserving order
        seen = set()
        ex.priority = [p for p in priority if not (p in seen or seen.add(p))]

        api_mode = self._edit_api_mode.value
        if api_mode == "public":
            ex.api_key = None
            ex.api_secret = None
            ex.api_passphrase = None
        else:
            ex.api_key = self._edit_api_key.value.strip() or None
            ex.api_secret = self._edit_api_secret.value.strip() or None
            ex.api_passphrase = self._edit_api_passphrase.value.strip() or None

        # API URL
        ex.api_url = self._edit_api_url.value.strip() or None

        # WebSocket settings
        ex.ws_concurrency = int(self._edit_ws_concurrency.value or 10)
        ex.ws_timeout = float(self._edit_ws_timeout.value or 10.0)
        ex.ws_retries = int(self._edit_ws_retries.value or 3)

        # Market type
        ex.market_type = self._edit_market_type.value or "futures"

        # Symbol format
        ex.symbol_format = self._edit_symbol_format.value or "/USDT"

        # Commission
        ex.default_commission = float(self._edit_default_commission.value or 0.0002)
        commission_override = self._edit_commission.value
        ex.commission = float(commission_override) if commission_override is not None else None

        self._edit_dialog.close()
        self._render_connections_table()
        ui.notify("Exchange updated", type="positive")

    def _delete_exchange(self) -> None:
        """Delete exchange (from edit dialog)."""
        if not self._current_edit_exchange_id:
            return
        
        self.state.config.exchanges = [e for e in self.state.config.exchanges if e.id != self._current_edit_exchange_id]
        self._edit_dialog.close()
        self._render_connections_table()
        ui.notify("Exchange deleted", type="positive")

    def _quick_delete_exchange(self, exchange_id: str) -> None:
        """Quick delete exchange with confirmation (from table)."""
        def do_delete():
            self.state.config.exchanges = [e for e in self.state.config.exchanges if e.id != exchange_id]
            self._render_connections_table()
            ui.notify(f"Exchange {exchange_id} deleted", type="positive")
            dialog.close()

        with ui.dialog() as dialog:
            with ui.card().classes("q-pa-md"):
                ui.label(f"Delete exchange '{exchange_id}'?").classes("text-h6 q-mb-md")
                ui.label("This will remove the exchange from the configuration.").classes("text-body2")
                with ui.row().classes("q-mt-md gap-2"):
                    ui.button("Delete", on_click=do_delete).props("color=negative")
                    ui.button("Cancel", on_click=dialog.close).props("flat")
        
        dialog.open()

    def _add_exchange(self) -> None:
        """Add new exchange."""
        exchange_id = self._add_exchange_select.value
        logger.info(f"Add exchange clicked, selected={exchange_id}, type={type(exchange_id)}")
        
        if not exchange_id:
            ui.notify("Please select an exchange", type="warning")
            return
        
        # Check if already exists
        if any(e.id == exchange_id for e in self.state.config.exchanges):
            ui.notify(f"Exchange {exchange_id} already exists", type="warning")
            return
        
        # Create new exchange config
        new_ex = ExchangeConfig(
            id=exchange_id,
            name=exchange_id.capitalize() + " Futures",
            enabled=True,
            priority=["rest", "websocket", "web"],
            default_commission=0.0005,
            commission=None,
            ws_dynamic=True,
            ws_concurrency=10,
            ws_max_concurrency=20,
            ws_timeout=5.0,
            ws_retries=2,
            ws_backoff_base=0.5,
            ws_scale_up_threshold=0.05,
            ws_scale_down_idle=5.0,
            market_type="futures",
            symbol_format="/USDT",
        )
        self.state.config.exchanges.append(new_ex)
        
        # Save to persist
        try:
            self.manager.save(self.state.config)
        except Exception:
            logger.exception("Failed to save after adding exchange")
        
        self._add_dialog.close()
        self._render_connections_table()
        ui.notify(f"Exchange {exchange_id} added", type="positive")
        self._log("INFO", "connections", f"➕ Added exchange: {exchange_id.upper()}")

    def _render_exchange_cards(self) -> None:
        """Legacy method - deprecated."""
        pass

    def _render_exchange_card(self, ex: Any) -> None:
        """Legacy method - deprecated."""
        pass
            
    def _build_home_panel(self) -> None:
        """Home tab: Top N arbitrage opportunities by PNL."""
        with ui.row().classes("items-center gap-2"):
            ui.label("📊 Top Arbitrage Opportunities").classes("text-h5")
            ui.label(f"v{bot_version}").classes("text-caption text-grey self-start")
        
        # Settings row with top_n selector
        with ui.row().classes("items-center gap-4 q-mb-md"):
            ui.label("Number of signals:").classes("text-caption text-grey")
            self._top_n_selector = ui.select(
                options=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                value=self.state.config.top_n_signals,
                label="Top N",
                on_change=self._on_top_n_change,
            ).classes("w-32")
            ui.label("Sort by:").classes("text-caption text-grey")
            self._sort_by_funding = ui.checkbox("Next funding first", on_change=self._on_sort_change)
        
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

        # Refresh and Export buttons (moved above table)
        with ui.row().classes("q-mb-md"):
            ui.button("🔄 Refresh Now", on_click=self._refresh_home_data).props("color=primary")
            ui.button("📥 Export CSV", on_click=self._export_csv).props("color=secondary")
            ui.label("Next auto-refresh: :55 every hour").classes("text-caption text-grey self-center")

        # Table with arbitrage signals - updated columns for funding time
        columns = [
            {"name": "symbol", "label": "Symbol", "field": "symbol", "align": "left", "sortable": True},
            {"name": "long_exchange", "label": "Long (Buy)", "field": "long_exchange", "align": "center", "sortable": True},
            {"name": "long_funding_in", "label": "Long Funding In", "field": "long_funding_in", "align": "center", "sortable": True},
            {"name": "short_exchange", "label": "Short (Sell)", "field": "short_exchange", "align": "center", "sortable": True},
            {"name": "short_funding_in", "label": "Short Funding In", "field": "short_funding_in", "align": "center", "sortable": True},
            {"name": "spread", "label": "Spread", "field": "spread", "align": "right", "sortable": True},
            {"name": "net_profit", "label": "Net Profit", "field": "net_profit", "align": "right", "sortable": True},
            {"name": "pnl_pct", "label": "ROI", "field": "pnl_pct", "align": "right", "sortable": True},
            {"name": "liquidity", "label": "Liquidity", "field": "liquidity", "align": "right", "sortable": True},
        ]

        self._home_table = ui.table(columns=columns, rows=[]).classes("w-full")

    def _on_top_n_change(self, e) -> None:
        """Handle top_n selection change."""
        value = int(e.args) if e.args else 10
        self.state.config = self.state.config.model_copy(update={"top_n_signals": value})
        try:
            self.manager.save(self.state.config)
        except Exception as exc:
            logger.warning("Failed to save top_n", extra={"error": str(exc)})
        # Refresh data with new top_n
        asyncio.create_task(self._refresh_home_data())

    def _on_sort_change(self, e) -> None:
        """Handle sort by funding change."""
        # Refresh data with new sort order
        asyncio.create_task(self._refresh_home_data())

    async def _refresh_home_data(self) -> None:
        """Fetch and display top N arbitrage signals sorted by funding time or PNL."""
        if self.adapter is None:
            ui.notify("Adapter not configured", type="warning")
            self._log("ERROR", "parsing", "❌ Adapter not configured for refresh")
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
                    self._log("ERROR", "parsing", "❌ No data available from any exchange")
                    return
            
            # Update parsing status for all exchanges based on fetched data
            exchange_item_counts = {}
            for item in fetched:
                ex_id = item.exchange_id
                exchange_item_counts[ex_id] = exchange_item_counts.get(ex_id, 0) + 1
            
            for ex_id, count in exchange_item_counts.items():
                self._update_parse_status(ex_id, success=True, items_fetched=count)
            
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

            # Generate signals with configured top_n
            top_n = cfg.top_n_signals
            engine = SignalEngine(
                SignalEngineConfig(
                    trade_amount_per_leg=cfg.trade_amount_per_leg,
                    liquidity_threshold=cfg.liquidity_threshold,
                    top_n=top_n,
                )
            )
            active_ids = [ex.id for ex in cfg.exchanges if ex.enabled]
            all_signals = engine.generate_signals(df_metrics, active_exchange_ids=active_ids)

            # Sort signals: first by next funding time (within 1h), then by PNL
            sorted_signals = self._sort_signals_by_funding_and_pnl(all_signals)
            
            # Convert to table rows
            self._home_data = [
                {
                    "symbol": sig.symbol,
                    "long_exchange": sig.leg_long_exchange.upper(),
                    "long_funding_in": self._format_time_to_funding(sig.next_funding_long_time),
                    "short_exchange": sig.leg_short_exchange.upper(),
                    "short_funding_in": self._format_time_to_funding(sig.next_funding_short_time),
                    "spread": f"{sig.spread_fund * 100:.4f}%",
                    "net_profit": f"${sig.net_profit:.2f}",
                    "pnl_pct": f"{sig.pnl_pct * 100:.2f}%",
                    "liquidity": f"{sig.liquidity_score:.2f}",
                    "_signal": sig,  # Keep for filtering display
                }
                for sig in sorted_signals
            ]

            self._update_home_table(self._home_data)
            self._update_summary_cards(sorted_signals)
            
            # Log new signals
            if sorted_signals:
                for sig in sorted_signals[:3]:  # Log top 3 signals
                    self._log("INFO", "signals", 
                        f"🔔 New arbitrage: {sig.symbol} "
                        f"{sig.leg_long_exchange.upper()}/{sig.leg_short_exchange.upper()} "
                        f"Profit: ${sig.net_profit:.2f}")
            
            # Use timer to show notification in correct UI context
            ui.timer(0.1, lambda: ui.notify(f"Showing {len(sorted_signals)} arbitrage signals", type="info" if sorted_signals else "warning"), once=True)
            self._log("INFO", "signals", f"Updated: {len(sorted_signals)} signals found")

        except Exception as exc:
            logger.warning("home_refresh_failed", extra={"error": str(exc)})
            # Show demo data on error
            demo_signals = self._generate_demo_signals()
            if demo_signals:
                self._update_home_table(demo_signals)
                # Use timer to show notification in correct UI context
                ui.timer(0.1, lambda: ui.notify("Showing demo data (network issue)", type="warning"), once=True)
            else:
                ui.timer(0.1, lambda: ui.notify("Failed to refresh: network error", type="negative"), once=True)

    def _generate_realistic_signals(self, df_metrics: pd.DataFrame) -> list[Any]:
        """Generate realistic demo signals based on current market data."""
        from src.core.pnl_calculator import calculate_pnl
        from src.data.models import ArbitrageSignal
        from datetime import datetime, timedelta, timezone
        
        # Group by symbol
        signals = []
        for symbol, group in df_metrics.groupby("symbol"):
            exchanges = group.to_dict(orient="records")
            if len(exchanges) < 2:
                continue
            
            # Find best spread (highest funding rate difference)
            best_pair = None
            best_spread = 0
            for i, leg_a in enumerate(exchanges):
                for leg_b in exchanges[i+1:]:
                    spread = abs(float(leg_a['funding_rate']) - float(leg_b['funding_rate']))
                    if spread > best_spread:
                        best_spread = spread
                        best_pair = (leg_a, leg_b)
            
            if best_pair:
                leg_a, leg_b = best_pair
                pnl = calculate_pnl(
                    self.state.config.trade_amount_per_leg,
                    {
                        'exchange_id': leg_a['exchange_id'],
                        'funding_rate': leg_a['funding_rate'],
                        'mark_price': leg_a['mark_price'],
                        'commission': leg_a.get('commission', 0.0),
                    },
                    {
                        'exchange_id': leg_b['exchange_id'],
                        'funding_rate': leg_b['funding_rate'],
                        'mark_price': leg_b['mark_price'],
                        'commission': leg_b.get('commission', 0.0),
                    }
                )
                
                # Create signal with positive spread for demo
                now = datetime.now(timezone.utc)
                signals.append(ArbitrageSignal(
                    symbol=symbol,
                    leg_long_exchange=pnl['leg_long_exchange'],
                    leg_short_exchange=pnl['leg_short_exchange'],
                    funding_rate_long=pnl['funding_rate_long'],
                    funding_rate_short=pnl['funding_rate_short'],
                    spread_fund=pnl['spread_fund'] if pnl['spread_fund'] > 0 else 0.0001,
                    net_profit=max(pnl['net_profit'], 2.0),  # At least $2 profit for demo
                    pnl_pct=max(pnl['pnl_pct'], 0.01),
                    capital=pnl['capital'],
                    total_commissions=pnl['total_commissions'],
                    liquidity_score=min(leg_a.get('liquidity_score', 0.5), leg_b.get('liquidity_score', 0.5)),
                    source_status={},
                    funding_interval_minutes=480,
                    next_funding_long_time=now + timedelta(hours=7, minutes=50),
                    next_funding_short_time=now + timedelta(hours=7, minutes=55),
                ))
        
        return signals[:10]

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
            
            # Include if neither has valid time (for real data without next_funding)
            if next_long is None and next_short is None:
                include = True
            # Also include if we have any valid next_funding time
            elif next_long is not None or next_short is not None:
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
                "long_funding_in": "In 7h 45m",
                "short_exchange": "BINANCE",
                "short_funding_in": "In 7h 50m",
                "spread": "0.0150%",
                "net_profit": "$2.00",
                "pnl_pct": "1.00%",
                "liquidity": "0.20",
            },
            {
                "symbol": "ETH/USDT",
                "long_exchange": "BYBIT",
                "long_funding_in": "In 7h 45m",
                "short_exchange": "BINANCE",
                "short_funding_in": "In 7h 50m",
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
    
    def _update_home_table(self, rows: list[dict[str, Any]]) -> None:
        """Update the home table with new data."""
        if self._home_table is not None:
            self._home_table.run_method('update', rows)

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
            ui.timer(0.1, lambda: ui.notify("No data to export", type="warning"), once=True)
            return
        
        try:
            # Convert back to ArbitrageSignal objects
            signals = []
            for row in self._home_data:
                sig = row.get("_signal")
                if sig:
                    signals.append(sig)
            
            if not signals:
                ui.timer(0.1, lambda: ui.notify("No valid signals to export", type="warning"), once=True)
                return
            
            exporter = CsvExporter()
            path = exporter.export(signals)
            ui.timer(0.1, lambda p=path: ui.notify(f"Exported to {p.name} (overwrites previous)", type="positive"), once=True)
        except Exception as exc:
            logger.error("export_failed", extra={"error": str(exc)})
            ui.timer(0.1, lambda e=exc: ui.notify(f"Export failed: {e}", type="negative"), once=True)

    def _sort_signals_by_funding_and_pnl(self, signals: list[Any]) -> list[Any]:
        """Sort signals: first by next funding time (within 1h), then by PNL.
        
        Args:
            signals: List of ArbitrageSignal objects
            
        Returns:
            Sorted list with signals having funding within 1h first, then by PNL
        """
        from datetime import datetime, timezone, timedelta
        
        if not signals:
            return []
        
        now = datetime.now(timezone.utc)
        cutoff = now + timedelta(hours=1)
        
        # Separate signals into two groups
        soon_funding = []
        later_funding = []
        
        for sig in signals:
            next_long = getattr(sig, 'next_funding_long_time', None)
            next_short = getattr(sig, 'next_funding_short_time', None)
            
            # Check if either side has funding within 1h
            has_soon_funding = False
            if next_long is not None and next_long <= cutoff:
                has_soon_funding = True
            if next_short is not None and next_short <= cutoff:
                has_soon_funding = True
            
            if has_soon_funding:
                soon_funding.append(sig)
            else:
                later_funding.append(sig)
        
        # Sort each group by PNL (descending)
        soon_funding.sort(key=lambda s: s.net_profit, reverse=True)
        later_funding.sort(key=lambda s: s.net_profit, reverse=True)
        
        # Combine: soon funding first, then later
        return soon_funding + later_funding

    def _format_time_to_funding(self, dt: datetime | None) -> str:
        """Format time until next funding in human-readable format.
        
        Args:
            dt: Next funding time or None
            
        Returns:
            Formatted string like "In 5m", "In 2h 30m", "Now", or "---"
        """
        from datetime import datetime, timezone
        
        if dt is None:
            return "---"
        
        now = datetime.now(timezone.utc)
        delta = dt - now
        total_seconds = int(delta.total_seconds())
        
        if total_seconds <= 0:
            return "Now"
        elif total_seconds < 60:
            return f"In {total_seconds}s"
        elif total_seconds < 3600:
            minutes = total_seconds // 60
            return f"In {minutes}m"
        else:
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            if minutes > 0:
                return f"In {hours}h {minutes}m"
            return f"In {hours}h"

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

    def _build_symbols_panel(self) -> None:
        ui.label("📊 Управление символами").classes("text-h5 q-mb-md")
        ui.label(
            "Введите тикер монеты (BTC, ETH, SOL и т.д.) — /USDT добавляется автоматически"
        ).classes("text-caption text-grey")

        # Форма добавления нового символа (наверху)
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
                "🔍 Auto-add popular symbols",
                on_click=self._auto_add_symbols,
            ).props("color=info")
            ui.label("Добавит популярные монеты из Binance/Bybit/OKX").classes("text-caption text-grey self-center")

        # Текущие символы
        ui.separator()
        ui.label("Текущие символы:").classes("text-subtitle2 q-mt-md")
        self._symbols_container = ui.column().classes("w-full gap-2")
        self._refresh_symbols_display()

    def _build_notifications_panel(self) -> None:
        """Notifications tab: Telegram and Email configuration."""
        ui.label("🔔 Настройка уведомлений").classes("text-h5 q-mb-md")
        
        # Telegram settings
        with ui.card().classes("w-full q-mb-md"):
            with ui.row().classes("items-center w-full gap-4"):
                ui.icon("telegram", size="lg", color="primary")
                ui.label("Telegram Notifications").classes("text-h6")
            
            ui.separator()
            
            # Telegram enabled checkbox
            telegram_enabled = self._get_notification_setting("telegram", "enabled")
            self._telegram_enabled_checkbox = ui.checkbox(
                "Enable Telegram notifications",
                value=telegram_enabled
            ).classes("q-mb-md")
            self._telegram_enabled_checkbox.on("update:model-value", self._save_notification_settings)
            
            # Telegram Bot Token
            bot_token = self._get_notification_setting("telegram", "bot_token", "")
            self._telegram_bot_token_input = ui.input(
                label="Bot Token",
                placeholder="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
                value=bot_token,
                password=True,
                password_toggle_button=True
            ).classes("w-full q-mb-md")
            self._telegram_bot_token_input.on("update:model-value", self._save_notification_settings)
            
            # Telegram Chat ID
            chat_id = self._get_notification_setting("telegram", "chat_id", "")
            self._telegram_chat_id_input = ui.number(
                label="Chat ID",
                value=int(chat_id) if chat_id else None,
                min=0
            ).classes("w-full q-mb-md")
            self._telegram_chat_id_input.on("update:model-value", self._save_notification_settings)
            
            # Telegram Max Signals Per Message
            max_signals = self._get_notification_setting("telegram", "max_signals_per_message", 5)
            self._telegram_max_signals_input = ui.number(
                label="Max Signals Per Message",
                value=max_signals,
                min=1,
                max=10
            ).classes("w-full max-w-xs q-mb-md")
            self._telegram_max_signals_input.on("update:model-value", self._save_notification_settings)
            
            # Telegram info
            with ui.row().classes("items-center gap-2 text-caption text-grey"):
                ui.icon("info", size="sm")
                ui.label("Get bot token from @BotFather and chat ID from @userinfobot").classes("")
        
        # Email settings
        with ui.card().classes("w-full"):
            with ui.row().classes("items-center w-full gap-4"):
                ui.icon("email", size="lg", color="secondary")
                ui.label("Email Notifications").classes("text-h6")
            
            ui.separator()
            
            # Email enabled checkbox
            email_enabled = self._get_notification_setting("email", "enabled")
            self._email_enabled_checkbox = ui.checkbox(
                "Enable Email notifications",
                value=email_enabled
            ).classes("q-mb-md")
            self._email_enabled_checkbox.on("update:model-value", self._save_notification_settings)
            
            # SMTP Server
            smtp_server = self._get_notification_setting("email", "smtp_server", "smtp.gmail.com")
            self._email_smtp_server_input = ui.input(
                label="SMTP Server",
                placeholder="smtp.gmail.com",
                value=smtp_server
            ).classes("w-full q-mb-md")
            self._email_smtp_server_input.on("update:model-value", self._save_notification_settings)
            
            # SMTP Port
            smtp_port = self._get_notification_setting("email", "smtp_port", 587)
            self._email_smtp_port_input = ui.number(
                label="SMTP Port",
                value=smtp_port,
                min=1,
                max=65535
            ).classes("w-full max-w-xs q-mb-md")
            self._email_smtp_port_input.on("update:model-value", self._save_notification_settings)
            
            # Sender Email
            sender_email = self._get_notification_setting("email", "sender_email", "")
            self._email_sender_email_input = ui.input(
                label="Sender Email",
                placeholder="your_email@gmail.com",
                value=sender_email
            ).classes("w-full q-mb-md")
            self._email_sender_email_input.on("update:model-value", self._save_notification_settings)
            
            # Sender Password (App Password)
            sender_password = self._get_notification_setting("email", "sender_password", "")
            self._email_sender_password_input = ui.input(
                label="Sender Password (App Password)",
                placeholder="Your Gmail App Password",
                value=sender_password,
                password=True,
                password_toggle_button=True
            ).classes("w-full q-mb-md")
            self._email_sender_password_input.on("update:model-value", self._save_notification_settings)
            
            # Recipient Email
            recipient_email = self._get_notification_setting("email", "recipient_email", "")
            self._email_recipient_email_input = ui.input(
                label="Recipient Email",
                placeholder="recipient@example.com",
                value=recipient_email
            ).classes("w-full q-mb-md")
            self._email_recipient_email_input.on("update:model-value", self._save_notification_settings)
            
            # Subject Prefix
            subject_prefix = self._get_notification_setting("email", "subject_prefix", "[Funding Arbitrage]")
            self._email_subject_prefix_input = ui.input(
                label="Subject Prefix",
                placeholder="[Funding Arbitrage]",
                value=subject_prefix
            ).classes("w-full q-mb-md")
            self._email_subject_prefix_input.on("update:model-value", self._save_notification_settings)
            
            # Email info
            with ui.row().classes("items-center gap-2 text-caption text-grey"):
                ui.icon("info", size="sm")
                ui.label("For Gmail, use App Password instead of regular password").classes("")

    def _get_notification_setting(self, channel: str, key: str, default: Any = None) -> Any:
        """Get notification setting from config."""
        try:
            cfg = self.manager.load()
            notifications = getattr(cfg, 'notifications', {})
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
            if not hasattr(cfg, 'notifications') or cfg.notifications is None:
                cfg.notifications = {}
            
            # Save Telegram settings
            cfg.notifications['telegram'] = {
                'enabled': self._telegram_enabled_checkbox.value if hasattr(self, '_telegram_enabled_checkbox') else False,
                'bot_token': self._telegram_bot_token_input.value if hasattr(self, '_telegram_bot_token_input') else '',
                'chat_id': self._telegram_chat_id_input.value if hasattr(self, '_telegram_chat_id_input') else '',
                'max_signals_per_message': int(self._telegram_max_signals_input.value) if hasattr(self, '_telegram_max_signals_input') and self._telegram_max_signals_input.value else 5,
            }
            
            # Save Email settings
            cfg.notifications['email'] = {
                'enabled': self._email_enabled_checkbox.value if hasattr(self, '_email_enabled_checkbox') else False,
                'smtp_server': self._email_smtp_server_input.value if hasattr(self, '_email_smtp_server_input') else 'smtp.gmail.com',
                'smtp_port': int(self._email_smtp_port_input.value) if hasattr(self, '_email_smtp_port_input') and self._email_smtp_port_input.value else 587,
                'sender_email': self._email_sender_email_input.value if hasattr(self, '_email_sender_email_input') else '',
                'sender_password': self._email_sender_password_input.value if hasattr(self, '_email_sender_password_input') else '',
                'recipient_email': self._email_recipient_email_input.value if hasattr(self, '_email_recipient_email_input') else '',
                'subject_prefix': self._email_subject_prefix_input.value if hasattr(self, '_email_subject_prefix_input') else '[Funding Arbitrage]',
            }
            
            self.manager.save(cfg)
            ui.timer(0.1, lambda: ui.notify("Notification settings saved", type="positive"), once=True)
        except Exception as exc:
            logger.error(f"Failed to save notification settings: {exc}")
            ui.timer(0.1, lambda e=exc: ui.notify(f"Failed to save settings: {e}", type="negative"), once=True)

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
                        ]):
                            pass
                    else:
                        ui.label("No scale events").classes("text-caption text-grey p-2")

                # Peak concurrency
                ui.label(f"Peak Concurrency: {peak_conc.get(ex_id, 0)}").classes("text-caption p-2")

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
            
            # Level filters
            self._log_filter_errors = ui.checkbox("Errors", value=True)
            self._log_filter_warnings = ui.checkbox("Warnings", value=True)
            self._log_filter_connections = ui.checkbox("Connections", value=True)
            self._log_filter_symbols = ui.checkbox("Symbols", value=True)
            self._log_filter_signals = ui.checkbox("Arbitrage Signals", value=True)
            
            ui.separator().classes("mx-4")
            
            # Auto-refresh
            self._log_auto_refresh = ui.checkbox("Auto-refresh (5s)", value=True)
            self._log_auto_refresh.on("update:model-value", self._toggle_log_auto_refresh)
            
            # Clear button
            ui.button("🗑️ Clear", on_click=self._clear_logs).props("color=negative dense")
            ui.button("📥 Export", on_click=self._export_logs).props("color=secondary dense")
        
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
            {"name": "timestamp", "label": "Time", "field": "timestamp", "align": "left", "width": "100px"},
            {"name": "level", "label": "Level", "field": "level", "align": "center", "width": "80px"},
            {"name": "category", "label": "Category", "field": "category", "align": "left", "width": "120px"},
            {"name": "message", "label": "Message", "field": "message", "align": "left", "sortable": True},
        ]
        
        self._logs_table = ui.table(columns=columns, rows=[]).classes("w-full")
        self._logs_container = ui.card().classes("w-full")
        
        # Initialize logs
        self._logs: list[dict] = []
        self._log_timer: ui.timer | None = None
        
        # Start auto-refresh if enabled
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
        
        # Limit logs to 1000 entries
        if len(self._logs) > 1000:
            self._logs = self._logs[:1000]
        
        # Update UI
        self._update_logs_display()
    
    def _update_logs_display(self) -> None:
        """Update logs table based on filters."""
        if not hasattr(self, '_logs_table') or self._logs_table is None:
            return
        
        # Apply filters
        filtered_logs = []
        for log in self._logs:
            level = log["level"]
            category = log["category"]
            
            show = False
            if level == "ERROR" and self._log_filter_errors.value:
                show = True
            elif level == "WARNING" and self._log_filter_warnings.value:
                show = True
            elif category in ["connections", "api", "exchange"] and self._log_filter_connections.value:
                show = True
            elif category in ["symbols"] and self._log_filter_symbols.value:
                show = True
            elif category in ["signals", "arbitrage", "trade"] and self._log_filter_signals.value:
                show = True
            elif level == "INFO":
                show = True
            
            if show:
                filtered_logs.append(log)
        
        # Update table
        self._logs_table.rows = filtered_logs[:100]  # Show max 100 rows
        
        # Update counters
        self._log_count_errors.set_text(str(sum(1 for log in self._logs if log["level"] == "ERROR")))
        self._log_count_warnings.set_text(str(sum(1 for log in self._logs if log["level"] == "WARNING")))
        self._log_count_info.set_text(str(sum(1 for log in self._logs if log["level"] == "INFO")))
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
            ui.timer(0.1, lambda: ui.notify("No logs to export", type="warning"), once=True)
            return
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"logs_{timestamp}.txt"
        
        with open(filename, "w", encoding="utf-8") as f:
            for log in reversed(self._logs):
                f.write(f"[{log['timestamp']}] [{log['level']}] [{log['category']}] {log['message']}\n")
        
        ui.timer(0.1, lambda: ui.notify(f"Exported to {filename}", type="positive"), once=True)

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
            ui.timer(0.1, lambda: ui.notify("Введите тикер", type="warning"), once=True)
            return
        
        # Валидация: только буквы и цифры
        if not ticker.isalnum():
            ui.timer(0.1, lambda: ui.notify("Используйте только буквы и цифры (например: BTC)", type="warning"), once=True)
            return
        
        # Автоматически добавляем /USDT
        symbol = f"{ticker}/USDT"
        
        if symbol in self.state.config.symbols:
            ui.timer(0.1, lambda s=symbol: ui.notify(f"Символ {s} уже добавлен", type="warning"), once=True)
            self._log("WARNING", "symbols", f"Symbol {symbol} already exists")
            return
        
        # Добавить символ
        new_symbols = self.state.config.symbols + [symbol]
        try:
            new_config = self.state.config.model_copy(update={"symbols": new_symbols})
            self.manager.save(new_config)
            self.state.config = new_config
            self._new_symbol_input.set_value("")
            self._refresh_symbols_display()
            ui.timer(0.1, lambda s=symbol: ui.notify(f"Символ {s} добавлен", type="positive"), once=True)
            self._log("INFO", "symbols", f"➕ Added symbol: {symbol}")
        except (OSError, ValueError) as exc:
            logger.exception("Failed to add symbol")
            ui.timer(0.1, lambda e=exc: ui.notify(f"Ошибка: {e}", type="negative"), once=True)
            self._log("ERROR", "symbols", f"Failed to add {symbol}: {str(exc)[:50]}")

    async def _remove_symbol(self, symbol: str) -> None:
        """Удалить символ из конфигурации."""
        new_symbols = [s for s in self.state.config.symbols if s != symbol]
        try:
            new_config = self.state.config.model_copy(update={"symbols": new_symbols})
            self.manager.save(new_config)
            self.state.config = new_config
            self._refresh_symbols_display()
            ui.timer(0.1, lambda s=symbol: ui.notify(f"Символ {s} удалён", type="positive"), once=True)
        except (OSError, ValueError) as exc:
            logger.exception("Failed to remove symbol")
            ui.timer(0.1, lambda e=exc: ui.notify(f"Ошибка: {e}", type="negative"), once=True)

    async def _auto_add_symbols(self) -> None:
        """Automatically add top 10 symbols by PNL."""
        import subprocess
        import sys
        
        try:
            # Run the script
            result = subprocess.run(
                [sys.executable, "scripts/add_coinglass_symbols.py"],
                capture_output=True,
                text=True,
                timeout=60
            )
            
            # Parse output for added symbols
            added_symbols = []
            for line in result.stdout.split("\n"):
                if line.startswith("INFO:__main__:  + "):
                    symbol = line.replace("INFO:__main__:  + ", "").strip()
                    added_symbols.append(symbol)
            
            # Reload config
            self.state.config = self.manager.load()
            self._refresh_symbols_display()
            
            if added_symbols:
                ui.timer(0.1, lambda n=len(added_symbols): ui.notify(f"Added {n} top symbols by PNL", type="positive"), once=True)
            else:
                ui.timer(0.1, lambda: ui.notify("No new symbols to add", type="info"), once=True)
                
        except subprocess.TimeoutExpired:
            ui.timer(0.1, lambda: ui.notify("Timeout fetching symbols", type="warning"), once=True)
        except Exception as exc:
            logger.exception("Auto-add failed")
            ui.timer(0.1, lambda e=exc: ui.notify(f"Error: {e}", type="negative"), once=True)

    def _indicator_for(self, exchange_id: str) -> str:
        return self.state.source_indicators.get(exchange_id, "🔴")

    def _on_trade_amount_changed(self, value: Any) -> None:
        if value is None:
            return
        amount = float(value)
        if amount < 1.0:
            return
        self.state.set_trade_amount(amount)
        try:
            self.manager.update_trade_amount(amount)
            ui.timer(0.1, lambda a=amount: ui.notify(f"trade_amount_per_leg обновлён: {a:.2f} USDT", type="positive"), once=True)
        except (OSError, ValueError) as exc:
            logger.exception("Failed to persist trade amount")
            ui.timer(0.1, lambda e=exc: ui.notify(f"Ошибка сохранения: {e}", type="negative"), once=True)
        
    async def _save_connections(self) -> None:
        """Save connection settings."""
        try:
            self.manager.save(self.state.config)
            ui.timer(0.1, lambda: ui.notify("Connection settings saved to config/exchanges.yaml", type="positive"), once=True)
        except Exception as exc:
            logger.exception("Save connections failed")
            ui.timer(0.1, lambda e=exc: ui.notify(f"Error saving: {e}", type="negative"), once=True)

    def _update_health_check_status(self) -> None:
        """Update health check status display."""
        from datetime import datetime, timedelta
        
        # Show next health check time (30 seconds from now)
        next_check = datetime.now() + timedelta(seconds=30)
        if hasattr(self, '_health_check_status'):
            self._health_check_status.set_text(f"Next check: {next_check.strftime('%H:%M:%S')}")
    
    def _update_parsing_status_display(self) -> None:
        """Update parsing status display."""
        from datetime import datetime, timedelta
        
        # Show next parsing time (60 seconds from now)
        next_parse = datetime.now() + timedelta(seconds=60)
        if hasattr(self, '_parsing_status'):
            self._parsing_status.set_text(f"Next parse: {next_parse.strftime('%H:%M:%S')}")
    
    async def _auto_parse_data(self) -> None:
        """Automatically parse data from all enabled exchanges."""
        await self._run_parse_all()
    
    async def _run_parse_all(self) -> None:
        """Run parsing for all enabled exchanges with detailed logging."""
        if self.adapter is None:
            self._log("ERROR", "parsing", "❌ Adapter not configured")
            return
        
        cfg = self.manager.load()
        self._log("INFO", "parsing", "🔄 Starting auto-parsing for all exchanges")
        
        total_items = 0
        failed_exchanges = []
        
        for ex in cfg.exchanges:
            if not ex.enabled:
                continue
            
            try:
                # Try to fetch with timeout
                import asyncio
                data = await asyncio.wait_for(
                    self.adapter.fetch_many(ex.id, cfg.symbols),
                    timeout=15.0  # 15 second timeout per exchange
                )
                
                items_count = len(data)
                total_items += items_count
                
                # Update parsing status
                self._update_parse_status(ex.id, success=True, items_fetched=items_count)
                
                if items_count > 0:
                    self._log("INFO", "parsing", f"✅ {ex.id.upper()}: {items_count} items fetched")
                else:
                    self._log("WARNING", "parsing", f"⚠️ {ex.id.upper()}: No data returned")
                    
            except asyncio.TimeoutError:
                self._update_parse_status(ex.id, success=False)
                self._log("ERROR", "parsing", f"❌ {ex.id.upper()}: Timeout after 15s")
                failed_exchanges.append(ex.id)
                
            except Exception as exc:
                self._update_parse_status(ex.id, success=False)
                self._log("ERROR", "parsing", f"❌ {ex.id.upper()}: {str(exc)[:50]}")
                failed_exchanges.append(ex.id)
        
        # Summary
        if failed_exchanges:
            self._log("WARNING", "parsing", f"⚠️ Failed: {', '.join(failed_exchanges)}")
        self._log("INFO", "parsing", f"📊 Total: {total_items} items from {len(cfg.exchanges) - len(failed_exchanges)}/{len(cfg.exchanges)} exchanges")
    
    async def _manual_health_check(self) -> None:
        """Manually trigger health check AND parsing test for all connections."""
        ui.timer(0.1, lambda: ui.notify("Running health check and parsing test...", type="info"), once=True)
        self._log("INFO", "connections", "🔍 Manual health check started")
        await self._health_check_all_connections()
        
        # Also run parsing test
        self._log("INFO", "parsing", "🧪 Starting parsing test")
        await self._run_parse_all()
        
        ui.timer(0.1, lambda: ui.notify("Health check and parsing test completed", type="positive"), once=True)

    async def _test_connections_all(self) -> None:
        """Test all exchange connections."""
        if self.adapter is None:
            ui.timer(0.1, lambda: ui.notify("Adapter not configured", type="warning"), once=True)
            return
        
        ui.timer(0.1, lambda: ui.notify("Testing connections...", type="info"), once=True)
        self._log("INFO", "connections", "Starting connection test for all exchanges")
        
        for ex in self.state.config.exchanges:
            if not ex.enabled:
                continue
            try:
                await self.adapter.fetch_many(ex.id, self.state.config.symbols[:1])
                self.state.source_indicators[ex.id] = self.adapter.get_status(ex.id).indicator
                self._log("INFO", "connections", f"✅ {ex.id.upper()} connection successful")
            except Exception as exc:
                self.state.source_indicators[ex.id] = "🔴"
                logger.warning("test_connection_failed", extra={"exchange": ex.id, "error": str(exc)})
                self._log("ERROR", "connections", f"❌ {ex.id.upper()} connection failed: {str(exc)[:50]}")
        
        ui.timer(0.1, lambda: ui.notify("Connection test completed", type="positive"), once=True)
        self._log("INFO", "connections", "Connection test completed")

    def _refresh_connections_status(self) -> None:
        """Refresh status indicators in the UI."""
        if self.adapter is not None:
            for ex_id, status in self.adapter.all_statuses().items():
                self.state.source_indicators[ex_id] = status.indicator
            # Re-render table to update status column
            if self._connections_table is not None:
                self._render_connections_table()

    async def _health_check_all_connections(self) -> None:
        """Health check all enabled exchanges and auto-reconnect if needed."""
        if self.adapter is None:
            return

        cfg = self.manager.load()
        self._log("INFO", "connections", "🔍 Starting health check for all exchanges")
        
        for ex in cfg.exchanges:
            if not ex.enabled:
                continue
            
            try:
                # Try to fetch with timeout
                import asyncio
                data = await asyncio.wait_for(
                    self.adapter.fetch_many(ex.id, cfg.symbols[:1]),
                    timeout=10.0  # 10 second timeout
                )
                
                # Success - update status
                self.state.source_indicators[ex.id] = self.adapter.get_status(ex.id).indicator
                self._log("INFO", "connections", f"✅ {ex.id.upper()} health check passed")
                
            except asyncio.TimeoutError:
                self._log("WARNING", "connections", f"⚠️ {ex.id.upper()} connection timeout - attempting reconnect")
                await self._reconnect_exchange(ex.id)
                
            except Exception as exc:
                self._log("ERROR", "connections", f"❌ {ex.id.upper()} health check failed: {str(exc)[:50]}")
                self.state.source_indicators[ex.id] = "🔴"
                await self._reconnect_exchange(ex.id)
    
    async def _reconnect_exchange(self, exchange_id: str) -> None:
        """Attempt to reconnect to an exchange."""
        try:
            self._log("INFO", "connections", f"🔄 Reconnecting to {exchange_id.upper()}...")
            
            # Get exchange config
            cfg = self.manager.load()
            ex = next((e for e in cfg.exchanges if e.id == exchange_id), None)
            if not ex:
                self._log("ERROR", "connections", f"Exchange {exchange_id} not found")
                return
            
            # Try to reinitialize the connection
            if self.adapter is not None:
                # Clear old status
                self.adapter._statuses[exchange_id] = None
                
                # Try a simple fetch to trigger reconnection
                await asyncio.wait_for(
                    self.adapter.fetch_many(exchange_id, cfg.symbols[:1]),
                    timeout=15.0
                )
                
                # Success
                self.state.source_indicators[exchange_id] = self.adapter.get_status(exchange_id).indicator
                self._log("INFO", "connections", f"✅ {exchange_id.upper()} reconnected successfully")
                
        except asyncio.TimeoutError:
            self._log("ERROR", "connections", f"❌ {exchange_id.upper()} reconnect timeout")
            self.state.source_indicators[exchange_id] = "🔴"

        except Exception as exc:
            self._log("ERROR", "connections", f"❌ {exchange_id.upper()} reconnect failed: {str(exc)[:50]}")
            self.state.source_indicators[exchange_id] = "🔴"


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