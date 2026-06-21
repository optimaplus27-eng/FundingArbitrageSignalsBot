"""Data processing pipeline: validate, normalize, metrics."""

from __future__ import annotations

import numpy as np
import pandas as pd
from pydantic import ValidationError

from src.data.models import RawFundingData


def _unify_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    if "/" in s:
        return s
    for quote in ("USDT", "USDC", "USD", "BUSD"):
        if s.endswith(quote) and len(s) > len(quote):
            base = s[: -len(quote)]
            return f"{base}/{quote}"
    return s


def validate_raw_data(df: pd.DataFrame) -> pd.DataFrame:
    """Validate rows via Pydantic and drop invalid / NaN records."""
    if df.empty:
        return df.copy()
    required = {"exchange_id", "symbol", "funding_rate", "mark_price"}
    missing = required - set(df.columns)
    if missing:
        msg = f"Missing columns: {missing}"
        raise ValueError(msg)
    work = df.dropna(subset=["funding_rate", "mark_price"]).copy()
    valid_rows: list[dict[str, object]] = []
    for _, row in work.iterrows():
        try:
            model = RawFundingData(
                exchange_id=str(row["exchange_id"]),
                symbol=str(row["symbol"]),
                funding_rate=float(row["funding_rate"]),
                mark_price=float(row["mark_price"]),
                open_interest=(
                    float(row["open_interest"])
                    if pd.notna(
                        row["open_interest"] if "open_interest" in row.index else None
                    )
                    else None
                ),
                volume_24h=(
                    float(row["volume_24h"])
                    if pd.notna(
                        row["volume_24h"] if "volume_24h" in row.index else None
                    )
                    else None
                ),
                funding_interval_minutes=(
                    int(row["funding_interval_minutes"])
                    if pd.notna(
                        row["funding_interval_minutes"]
                        if "funding_interval_minutes" in row.index
                        else None
                    )
                    else 480
                ),
                next_funding_time=(
                    row["next_funding_time"]
                    if pd.notna(
                        row["next_funding_time"]
                        if "next_funding_time" in row.index
                        else None
                    )
                    else None
                ),
            )
            valid_rows.append(model.model_dump())
        except (ValidationError, ValueError, TypeError):
            continue
    if not valid_rows:
        return pd.DataFrame(columns=list(work.columns))
    return pd.DataFrame(valid_rows)


def normalize_and_group(df: pd.DataFrame) -> pd.DataFrame:
    """Unify symbols and aggregate duplicate exchange+symbol rows."""
    if df.empty:
        return df.copy()
    out = df.copy()
    out["symbol"] = out["symbol"].astype(str).map(_unify_symbol)
    numeric_cols = ["funding_rate", "mark_price", "open_interest", "volume_24h"]
    for col in numeric_cols:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    agg: dict[str, str] = {
        "funding_rate": "mean",
        "mark_price": "mean",
        "open_interest": "sum",
        "volume_24h": "sum",
        "funding_interval_minutes": "first",
        "next_funding_time": "min",
    }
    present = {k: v for k, v in agg.items() if k in out.columns}
    grouped = (
        out.groupby(["symbol", "exchange_id"], as_index=False)
        .agg(present)
        .sort_values(["symbol", "exchange_id"])
        .reset_index(drop=True)
    )
    return grouped


def calculate_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Add Liquidity Score, Stability Index, and avg spread columns."""
    if df.empty:
        return df.copy()
    out = df.copy()
    oi = pd.to_numeric(out.get("open_interest", 0), errors="coerce").fillna(0.0)
    vol = pd.to_numeric(out.get("volume_24h", 0), errors="coerce").fillna(0.0)
    out["liquidity_score"] = np.where(vol > 0, oi / vol, 0.0)
    if "funding_rate" in out.columns:
        out["stability_index"] = out.groupby("symbol")["funding_rate"].transform(
            lambda s: float(s.var()) if len(s) > 1 else 0.0
        )
    else:
        out["stability_index"] = 0.0
    if "funding_rate" in out.columns:
        spread = out.groupby("symbol")["funding_rate"].transform(
            lambda s: float(s.max() - s.min()) if len(s) > 1 else 0.0,
        )
        out["avg_spread"] = spread.abs()
    else:
        out["avg_spread"] = 0.0
    return out
