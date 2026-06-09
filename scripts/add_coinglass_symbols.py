"""CoinGlass scraper for top arbitrage opportunities."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
import yaml

logger = logging.getLogger(__name__)


@dataclass
class CoinGlassSignal:
    """Signal from CoinGlass arbitrage list."""
    symbol: str
    apr: float
    net_funding_rate: float
    spread_rate: float
    open_interest: float


def parse_coinglass_arbitrage(top_n: int = 10) -> list[CoinGlassSignal]:
    """
    Parse CoinGlass funding rate arbitrage list.
    
    Note: CoinGlass page uses JavaScript rendering. We'll try to find 
    public API or use alternative method.
    
    For now, returns empty list - needs actual API endpoint discovery.
    """
    # TODO: Implement actual parsing when API endpoint is discovered
    # Alternative: Use manual whitelist or exchange APIs
    
    # For MVP, we'll use a predefined list of popular coins
    # that are likely to have good arbitrage opportunities
    popular_symbols = [
        "BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "AVAX", 
        "DOT", "LINK", "MATIC", "UNI", "ATOM", "LTC", "BCH"
    ]
    
    signals = []
    for symbol in popular_symbols[:top_n]:
        signals.append(CoinGlassSignal(
            symbol=f"{symbol}/USDT",
            apr=0.0,  # Placeholder
            net_funding_rate=0.0,
            spread_rate=0.0,
            open_interest=0.0
        ))
    
    return signals


def get_supported_symbols_by_exchange() -> dict[str, set[str]]:
    """
    Get list of supported symbols per exchange from their APIs.
    
    Returns:
        Dict mapping exchange_id to set of supported symbols (e.g., {"BTC/USDT", "ETH/USDT"})
    """
    supported = {
        "binance": set(),
        "bybit": set(),
        "okx": set()
    }
    
    # Fetch OKX supported symbols
    try:
        response = requests.get(
            "https://www.okx.com/api/v5/public/instruments?instType=SWAP",
            timeout=10
        )
        if response.status_code == 200:
            data = response.json()
            if data.get("code") == "0":
                for inst in data.get("data", []):
                    inst_id = inst.get("instId", "")
                    # Filter for USDT perpetual swaps
                    if inst_id.endswith("-USDT-SWAP"):
                        base = inst_id.replace("-USDT-SWAP", "")
                        supported["okx"].add(f"{base}/USDT")
                logger.info(f"OKX: {len(supported['okx'])} USDT swaps found")
    except Exception as e:
        logger.warning(f"Failed to fetch OKX instruments: {e}")
    
    # Fetch Binance supported symbols
    try:
        response = requests.get(
            "https://fapi.binance.com/fapi/v1/exchangeInfo",
            timeout=10
        )
        if response.status_code == 200:
            data = response.json()
            for symbol_info in data.get("symbols", []):
                symbol = symbol_info.get("symbol", "")
                if symbol.endswith("USDT") and symbol_info.get("status") == "TRADING":
                    # Format like BTCUSDT -> BTC/USDT
                    base = symbol.replace("USDT", "")
                    supported["binance"].add(f"{base}/USDT")
            logger.info(f"Binance: {len(supported['binance'])} symbols found")
    except Exception as e:
        logger.warning(f"Failed to fetch Binance exchange info: {e}")
    
    # Fetch Bybit supported symbols
    try:
        response = requests.get(
            "https://api.bybit.com/v5/market/instruments-info?category=linear",
            timeout=10
        )
        if response.status_code == 200:
            data = response.json()
            if data.get("retCode") == 0:
                for inst in data.get("result", {}).get("list", []):
                    symbol = inst.get("symbol", "")
                    if symbol.endswith("USDT"):
                        base = symbol.replace("USDT", "")
                        supported["bybit"].add(f"{base}/USDT")
                logger.info(f"Bybit: {len(supported['bybit'])} USDT perpetuals found")
    except Exception as e:
        logger.warning(f"Failed to fetch Bybit instruments: {e}")
    
    return supported


def find_common_symbols(
    supported: dict[str, set[str]], 
    exchanges: list[str],
    max_symbols: int = 50
) -> set[str]:
    """
    Find symbols supported by all specified exchanges.
    
    Prioritizes popular coins with good liquidity for arbitrage.
    
    Args:
        supported: Dict mapping exchange_id to set of symbols
        exchanges: List of exchange IDs to check (e.g., ["binance", "bybit", "okx"])
        max_symbols: Maximum number of symbols to return
    
    Returns:
        Set of common symbols across all exchanges (prioritized by popularity)
    """
    if not exchanges:
        return set()
    
    # Start with symbols from first exchange
    common = supported.get(exchanges[0], set()).copy()
    
    # Intersect with other exchanges
    for ex_id in exchanges[1:]:
        common &= supported.get(ex_id, set())
    
    # Priority list of popular coins for arbitrage
    popular_coins = [
        # Major coins
        "BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "AVAX", "DOT", "LINK", "MATIC",
        # Large cap
        "UNI", "ATOM", "LTC", "BCH", "ALGO", "FIL", "AAVE", "ETC", "NEAR", "APT",
        # Mid cap
        "ARB", "OP", "INJ", "SEI", "SUI", "TIA", "RUNE", "FTM", "EGLD", "XTZ",
        # Memecoins (high volatility = good arbitrage)
        "SHIB", "PEPE", "FLOKI", "BONK", "WIF", "BOME", "SLF", "MEW"
    ]
    
    # Sort: popular coins first, then alphabetically
    def sort_key(symbol: str) -> tuple[int, str]:
        base = symbol.split("/")[0]
        if base in popular_coins:
            return (popular_coins.index(base), symbol)
        return (1000, symbol)  # Low priority
    
    sorted_symbols = sorted(common, key=sort_key)
    
    return set(sorted_symbols[:max_symbols])


def add_new_symbols_to_config(
    config_path: Path,
    new_symbols: set[str],
    max_total_symbols: int = 50
) -> tuple[int, list[str]]:
    """
    Add new symbols to config/exchanges.yaml if they don't exist.
    
    Args:
        config_path: Path to exchanges.yaml
        new_symbols: Set of symbols to add (e.g., {"BTC/USDT", "ETH/USDT"})
        max_total_symbols: Maximum total symbols allowed
    
    Returns:
        Tuple of (number_added, list_of_added_symbols)
    """
    # Load config
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    
    # Get current symbols
    current_symbols = set(config.get("symbols", []))
    logger.info(f"Current symbols: {len(current_symbols)}")
    
    # Find new symbols to add
    symbols_to_add = new_symbols - current_symbols
    logger.info(f"New symbols to add: {len(symbols_to_add)}")
    
    # Check if adding would exceed limit
    if len(current_symbols) + len(symbols_to_add) > max_total_symbols:
        # Trim to fit
        allowed = max_total_symbols - len(current_symbols)
        if allowed <= 0:
            logger.warning("Symbol limit reached, no new symbols added")
            return 0, []
        
        # Prioritize major coins
        major_coins = ["BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "AVAX", "DOT", "LINK", "MATIC"]
        sorted_to_add = sorted(
            symbols_to_add,
            key=lambda s: (
                0 if any(s.startswith(f"{mc}/") for mc in major_coins) else 1,
                s
            )
        )
        symbols_to_add = set(sorted_to_add[:allowed])
        logger.info(f"Trimmed to {len(symbols_to_add)} symbols to stay within limit")
    
    # Add symbols
    added_symbols = []
    for symbol in sorted(symbols_to_add):
        config["symbols"].append(symbol)
        added_symbols.append(symbol)
        logger.info(f"Added symbol: {symbol}")
    
    # Save config
    with open(config_path, "w", encoding="utf-8") as f:
        yaml.dump(config, f, allow_unicode=True, sort_keys=False)
    
    logger.info(f"Config updated: {len(added_symbols)} symbols added")
    return len(added_symbols), added_symbols


def main() -> None:
    """Main entry point for CoinGlass symbol discovery."""
    logging.basicConfig(level=logging.INFO)
    
    config_path = Path("config/exchanges.yaml")
    
    logger.info("Starting CoinGlass symbol discovery...")
    
    # 1. Get supported symbols per exchange
    logger.info("Fetching supported symbols from exchanges...")
    supported = get_supported_symbols_by_exchange()
    
    for ex_id, symbols in supported.items():
        logger.info(f"  {ex_id}: {len(symbols)} symbols")
    
    # 2. Find common symbols across all enabled exchanges
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    
    enabled_exchanges = [ex["id"] for ex in config.get("exchanges", []) if ex.get("enabled", False)]
    logger.info(f"Enabled exchanges: {enabled_exchanges}")
    
    if len(enabled_exchanges) < 2:
        logger.warning("Need at least 2 enabled exchanges for arbitrage")
        return
    
    common_symbols = find_common_symbols(supported, enabled_exchanges, max_symbols=50)
    logger.info(f"Common symbols across {len(enabled_exchanges)} exchanges: {len(common_symbols)}")
    
    # 3. Add new symbols to config
    added_count, added_list = add_new_symbols_to_config(
        config_path,
        common_symbols,
        max_total_symbols=50
    )
    
    logger.info(f"✅ Added {added_count} new symbols:")
    for symbol in added_list:
        logger.info(f"  + {symbol}")
    
    logger.info("CoinGlass symbol discovery complete!")


if __name__ == "__main__":
    main()
