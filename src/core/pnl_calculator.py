"""PNL and ROI calculator — strictly per CODE_RULES.md."""

from __future__ import annotations

from typing import Any, TypedDict


class LegInput(TypedDict):
    exchange_id: str
    funding_rate: float
    mark_price: float
    commission: float


class PnlResult(TypedDict):
    leg_long_exchange: str
    leg_short_exchange: str
    funding_rate_long: float
    funding_rate_short: float
    spread_fund: float
    funding_long_pnl: float
    funding_short_pnl: float
    total_commissions: float
    net_profit: float
    capital: float
    pnl_pct: float
    volume_long: float
    volume_short: float


def _as_leg(data: dict[str, Any]) -> LegInput:
    return {
        "exchange_id": str(data["exchange_id"]),
        "funding_rate": float(data["funding_rate"]),
        "mark_price": float(data["mark_price"]),
        "commission": float(data["commission"]),
    }


def calculate_pnl(amount: float, d1: dict[str, Any], d2: dict[str, Any]) -> dict[str, Any]:
    """Compute funding arbitrage PNL for two exchange legs.

    Formula follows CODE_RULES.md: leg assignment by funding_rate, commissions
    doubled for open+close, netProfit rounded to integer USDT.

    Args:
        amount: Trade size per leg in USDT (trade_amount_per_leg).
        d1: First leg dict with exchange_id, funding_rate, mark_price, commission.
        d2: Second leg dict with the same keys.

    Returns:
        Dict with PNL breakdown and leg assignment fields.
    """
    leg_a = _as_leg(d1)
    leg_b = _as_leg(d2)

    if leg_a["funding_rate"] <= leg_b["funding_rate"]:
        long_leg, short_leg = leg_a, leg_b
    else:
        long_leg, short_leg = leg_b, leg_a

    vol_long = amount / long_leg["mark_price"]
    vol_short = amount / short_leg["mark_price"]
    price_long = long_leg["mark_price"]
    price_short = short_leg["mark_price"]
    rate_long = long_leg["funding_rate"]
    rate_short = short_leg["funding_rate"]
    fee_long = long_leg["commission"]
    fee_short = short_leg["commission"]

    funding_long_pnl = -(vol_long * price_long * rate_long)
    funding_short_pnl = vol_short * price_short * rate_short
    total_commissions = (price_long * vol_long * fee_long + price_short * vol_short * fee_short) * 2
    net_profit = round(funding_long_pnl + funding_short_pnl - total_commissions)
    capital = amount * 2
    pnl_pct = (net_profit / capital) * 100 if capital > 0 else 0.0
    spread_fund = rate_short - rate_long

    result: PnlResult = {
        "leg_long_exchange": long_leg["exchange_id"],
        "leg_short_exchange": short_leg["exchange_id"],
        "funding_rate_long": rate_long,
        "funding_rate_short": rate_short,
        "spread_fund": spread_fund,
        "funding_long_pnl": funding_long_pnl,
        "funding_short_pnl": funding_short_pnl,
        "total_commissions": total_commissions,
        "net_profit": float(net_profit),
        "capital": capital,
        "pnl_pct": pnl_pct,
        "volume_long": vol_long,
        "volume_short": vol_short,
    }
    return dict(result)