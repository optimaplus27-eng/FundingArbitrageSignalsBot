"""Test symbol format normalization."""

import pytest
from src.data.models import ExchangeConfig


def test_normalize_symbol_standard_format():
    """Test normalization with /USDT format."""
    config = ExchangeConfig(
        id="binance",
        name="Binance",
        default_commission=0.0004,
        symbol_format="/USDT",
    )
    
    # Уже в стандартном формате
    assert config.normalize_symbol("BTC/USDT") == "BTC/USDT"
    
    # С дефисом
    assert config.normalize_symbol("BTC-USDT") == "BTC/USDT"
    
    # Без разделителя
    assert config.normalize_symbol("BTCUSDT") == "BTC/USDT"
    
    # С суффиксом
    assert config.normalize_symbol("BTC-USDT.P") == "BTC/USDT"


def test_normalize_symbol_dash_format():
    """Test normalization with -USDT format."""
    config = ExchangeConfig(
        id="okx",
        name="OKX",
        default_commission=0.0005,
        symbol_format="-USDT",
    )
    
    assert config.normalize_symbol("BTC/USDT") == "BTC/USDT"
    assert config.normalize_symbol("BTCUSDT") == "BTC/USDT"
    assert config.normalize_symbol("BTC-USDT") == "BTC/USDT"


def test_normalize_symbol_no_separator():
    """Test normalization with USDT format (no separator)."""
    config = ExchangeConfig(
        id="bybit",
        name="Bybit",
        default_commission=0.0006,
        symbol_format="USDT",
    )
    
    assert config.normalize_symbol("BTC/USDT") == "BTC/USDT"
    assert config.normalize_symbol("BTCUSDT") == "BTC/USDT"
    assert config.normalize_symbol("BTC-USDT") == "BTC/USDT"


def test_normalize_symbol_with_suffix():
    """Test normalization with .USDT.P format (Deribit)."""
    config = ExchangeConfig(
        id="deribit",
        name="Deribit",
        default_commission=0.0004,
        symbol_format=".USDT.P",
    )
    
    assert config.normalize_symbol("BTC-USDT.P") == "BTC/USDT"
    assert config.normalize_symbol("BTC/USDT") == "BTC/USDT"
    assert config.normalize_symbol("BTCUSDT") == "BTC/USDT"


def test_normalize_symbol_case_insensitive():
    """Test that normalization is case-insensitive."""
    config = ExchangeConfig(
        id="binance",
        name="Binance",
        default_commission=0.0004,
        symbol_format="/USDT",
    )
    
    assert config.normalize_symbol("btc/usdt") == "BTC/USDT"
    assert config.normalize_symbol("btc-usdt") == "BTC/USDT"
    assert config.normalize_symbol("btcusdt") == "BTC/USDT"


def test_normalize_symbol_various_tokens():
    """Test normalization with different tokens."""
    config = ExchangeConfig(
        id="binance",
        name="Binance",
        default_commission=0.0004,
        symbol_format="/USDT",
    )
    
    assert config.normalize_symbol("ETH/USDT") == "ETH/USDT"
    assert config.normalize_symbol("SOL/USDT") == "SOL/USDT"
    assert config.normalize_symbol("ETHUSDT") == "ETH/USDT"
    assert config.normalize_symbol("SOLUSDT") == "SOL/USDT"
