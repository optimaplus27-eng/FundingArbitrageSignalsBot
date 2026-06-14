"""Main processing cycle: Fetch -> Pipeline -> Engine -> Output -> UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import structlog
import yaml

from src.core.signal_engine import SignalEngine, SignalEngineConfig
from src.data.exceptions import DataSourceError
from src.data.fallback_adapter import FallbackAdapter
from src.data.models import ArbitrageSignal, NormalizedFundingData
from src.data.pipeline import calculate_metrics, normalize_and_group, validate_raw_data
from src.output.csv_exporter import CsvExporter
from src.output.email_notifier import EmailNotifier
from src.output.telegram_notifier import TelegramNotifier
from src.output.validator import pre_output_validation
from src.ui.app import AppState
from src.utils.config_manager import ConfigManager

log = structlog.get_logger(__name__)


@dataclass
class AlertsConfig:
    telegram_enabled: bool = True
    telegram_max_per_message: int = 5
    email_enabled: bool = False
    email_subject_prefix: str = "[Funding Arbitrage]"
    csv_enabled: bool = True
    csv_output_dir: str = "data/signals"


@dataclass
class Orchestrator:
    """Coordinates the end-to-end signal generation pipeline."""

    adapter: FallbackAdapter
    config_manager: ConfigManager
    app_state: AppState
    alerts: AlertsConfig = field(default_factory=AlertsConfig)
    signal_engine: SignalEngine | None = None

    @classmethod
    def from_paths(
        cls,
        config_path: str | Path,
        alerts_path: str | Path,
        app_state: AppState,
    ) -> Orchestrator:
        manager = ConfigManager(config_path)
        adapter = FallbackAdapter.from_yaml(str(config_path))
        alerts = cls._load_alerts(alerts_path)
        return cls(
            adapter=adapter,
            config_manager=manager,
            app_state=app_state,
            alerts=alerts,
        )

    @staticmethod
    def _load_alerts(path: str | Path) -> AlertsConfig:
        alerts_file = Path(path)
        if not alerts_file.is_file():
            return AlertsConfig()
        with alerts_file.open(encoding="utf-8") as fh:
            raw: dict[str, Any] = yaml.safe_load(fh) or {}
        tg = raw.get("telegram", {})
        em = raw.get("email", {})
        csv_cfg = raw.get("csv", {})
        return AlertsConfig(
            telegram_enabled=bool(tg.get("enabled", True)),
            telegram_max_per_message=int(tg.get("max_signals_per_message", 5)),
            email_enabled=bool(em.get("enabled", False)),
            email_subject_prefix=str(em.get("subject_prefix", "[Funding Arbitrage]")),
            csv_enabled=bool(csv_cfg.get("enabled", True)),
            csv_output_dir=str(csv_cfg.get("output_dir", "data/signals")),
        )

    def _build_engine(self) -> SignalEngine:
        cfg = self.config_manager.load()
        self.app_state.config = cfg
        return SignalEngine(
            SignalEngineConfig(
                trade_amount_per_leg=cfg.trade_amount_per_leg,
                liquidity_threshold=cfg.liquidity_threshold,
            )
        )

    async def run_cycle(self) -> list[ArbitrageSignal]:
        """Execute one full Fetch -> Pipeline -> Engine -> Output cycle."""
        log.info("cycle_start")
        engine = self._build_engine()
        cfg = self.config_manager.load()
        self.app_state.config = cfg
        # Use all_symbols (manual + auto) from SymbolConfig
        all_symbols = cfg.symbols.all_symbols if hasattr(cfg.symbols, 'all_symbols') else cfg.symbols
        self.adapter.set_symbols(all_symbols)
        
        try:
            fetched = await self.adapter.fetch_all_enabled()
        except DataSourceError as exc:
            log.warn("cycle_fetch_failed", extra={"error": str(exc)})
            # Graceful degradation: return empty signals instead of crashing
            self._sync_ui_status()
            return []

        self._sync_ui_status()

        if not fetched:
            log.warn("cycle_no_data")
            return []

        metrics_df = self._to_metrics_df(fetched)
        if metrics_df.empty:
            log.warn("cycle_empty_metrics")
            return []

        active_ids = [ex.id for ex in self.app_state.config.exchanges if ex.enabled]
        source_status = {
            ex_id: status.indicator for ex_id, status in self.adapter.all_statuses().items()
        }
        signals = engine.generate_signals(
            metrics_df,
            active_exchange_ids=active_ids,
            source_status=source_status,
        )

        if not pre_output_validation(signals):
            log.warn("cycle_validation_failed", count=len(signals))
            return []

        await self._dispatch_output(signals)
        self._sync_ui_status()
        log.info("cycle_complete", signals=len(signals))
        return signals

    def _to_metrics_df(self, rows: list[NormalizedFundingData]) -> pd.DataFrame:
        cfg = self.config_manager.load()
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
                "funding_interval_minutes": getattr(row, "funding_interval_minutes", 480),
                "next_funding_time": getattr(row, "next_funding_time", None),
            }
            for row in rows
        ]
        df = pd.DataFrame(raw_rows)
        df = validate_raw_data(df)
        df = normalize_and_group(df)
        return calculate_metrics(df)

    async def _dispatch_output(self, signals: list[ArbitrageSignal]) -> None:
        if self.alerts.csv_enabled:
            path = CsvExporter(self.alerts.csv_output_dir).export(signals)
            log.info("csv_exported", path=str(path))
        if self.alerts.telegram_enabled:
            notifier = TelegramNotifier(max_signals_per_message=self.alerts.telegram_max_per_message)
            if notifier.is_configured():
                await notifier.send_signals(signals)
                log.info("telegram_sent", count=len(signals))
        if self.alerts.email_enabled:
            email = EmailNotifier(subject_prefix=self.alerts.email_subject_prefix)
            if email.is_configured():
                await email.send_signals(signals)
                log.info("email_sent", count=len(signals))

    def _sync_ui_status(self) -> None:
        for ex_id, status in self.adapter.all_statuses().items():
            self.app_state.source_indicators[ex_id] = status.indicator
        settings_ui = getattr(self.app_state, "settings_ui", None)
        if settings_ui is not None:
            settings_ui._refresh_status_indicators()