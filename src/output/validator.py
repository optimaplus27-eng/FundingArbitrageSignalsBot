"""Pre-output validation before CSV/Telegram/Email export."""

from __future__ import annotations

import logging

from src.data.models import ArbitrageSignal

logger = logging.getLogger(__name__)


def pre_output_validation(signals: list[ArbitrageSignal]) -> bool:
    """Validate signals before export.

    Checks per CODE_RULES.md:
    1. ArbitrageSignal serializes without errors
    2. net_profit > 0 and pnl_pct > 0
    3. No duplicate symbols (top-10 constraint)
    4. spread_fund != 0

    Args:
        signals: Candidate signals to export.

    Returns:
        True if all checks pass, False otherwise.
    """
    if not signals:
        logger.warning("pre_output_validation: empty signal list")
        return False

    if len(signals) > 10:
        logger.error("pre_output_validation: more than 10 signals in batch")
        return False

    seen_symbols: set[str] = set()
    for signal in signals:
        try:
            signal.model_dump_serializable()
        except (TypeError, ValueError) as exc:
            logger.error("pre_output_validation: serialization failed: %s", exc)
            return False

        if signal.net_profit <= 0 or signal.pnl_pct <= 0:
            logger.error(
                "pre_output_validation: non-positive PNL for %s",
                signal.symbol,
            )
            return False

        if signal.spread_fund == 0.0:
            logger.error("pre_output_validation: zero spread for %s", signal.symbol)
            return False

        if signal.symbol in seen_symbols:
            logger.error("pre_output_validation: duplicate symbol %s", signal.symbol)
            return False
        seen_symbols.add(signal.symbol)

    return True