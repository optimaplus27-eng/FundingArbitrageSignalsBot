"""Alert channel configuration (Telegram, Email, CSV)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass
class AlertsConfig:
    telegram_enabled: bool = True
    telegram_max_per_message: int = 5
    email_enabled: bool = False
    email_subject_prefix: str = "[Funding Arbitrage]"
    csv_enabled: bool = True
    csv_output_dir: str = "data/signals"


def load_alerts_config(path: str | Path) -> AlertsConfig:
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
