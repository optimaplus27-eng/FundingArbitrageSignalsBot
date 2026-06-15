"""Data layer: models, fallback adapters, pipeline."""

from src.data.exceptions import DataSourceError
from src.data.fallback_adapter import FallbackAdapter, ExchangeStatus
from src.data.models import (
    ArbitrageSignal,
    ExchangeConfig,
    NormalizedFundingData,
    RawFundingData,
)
from src.data.pipeline import calculate_metrics, normalize_and_group, validate_raw_data

__all__ = [
    "ArbitrageSignal",
    "DataSourceError",
    "ExchangeConfig",
    "ExchangeStatus",
    "FallbackAdapter",
    "NormalizedFundingData",
    "RawFundingData",
    "calculate_metrics",
    "normalize_and_group",
    "validate_raw_data",
]