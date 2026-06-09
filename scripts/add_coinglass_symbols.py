"""CoinGlass scraper for top arbitrage opportunities by PNL."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
import yaml

logger = logging.getLogger(__name__)


@dataclass
class ArbitrageOpportunity:
    """Arbitrage opportunity with PNL data."""
    symbol: str
    pnl_usd: float
    pnl_pct: float
    spread: float
    long_exchange: str
    short_exchange: str


def get_funding_rates_from_exchanges(
    symbols: list[str],
    enabled_exchanges: list[str]
) -> dict[str, dict[str, float]]:
    """
    Get funding rates for symbols from enabled exchanges.
    
    Returns:
        Dict: {symbol: {exchange_id: funding_rate}}
    """
    funding_data: dict[str, dict[str, float]] = {symbol: {} for symbol in symbols}
    
    # Fetch from Binance
    if "binance" in enabled_exchanges:
        try:
            response = requests.get(
                "https://fapi.binance.com/fapi/v1/premiumIndex",
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                for item in data:
                    symbol_raw = item.get("symbol", "")
                    # Convert BTCUSDT -> BTC/USDT
                    if symbol_raw.endswith("USDT"):
                        symbol_normalized = f"{symbol_raw.replace('USDT', '')}/USDT"
                        if symbol_normalized in funding_data:
                            funding_data[symbol_normalized]["binance"] = float(item.get("lastFundingRate", 0))
                logger.info(f"Binance: fetched {len(funding_data)} symbols")
        except Exception as e:
            logger.warning(f"Failed to fetch Binance funding rates: {e}")
    
    # Fetch from Bybit
    if "bybit" in enabled_exchanges:
        try:
            response = requests.get(
                "https://api.bybit.com/v5/market/tickers?category=linear",
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                if data.get("retCode") == 0:
                    for item in data.get("result", {}).get("list", []):
                        symbol_raw = item.get("symbol", "")
                        if symbol_raw.endswith("USDT"):
                            symbol_normalized = f"{symbol_raw.replace('USDT', '')}/USDT"
                            if symbol_normalized in funding_data:
                                funding_data[symbol_normalized]["bybit"] = float(item.get("fundingRate", 0))
                    logger.info(f"Bybit: fetched {len(funding_data)} symbols")
        except Exception as e:
            logger.warning(f"Failed to fetch Bybit funding rates: {e}")
    
    # Fetch from OKX
    if "okx" in enabled_exchanges:
        try:
            for symbol in symbols:
                base = symbol.split("/")[0]
                inst_id = f"{base}-USDT-SWAP"
                
                response = requests.get(
                    f"https://www.okx.com/api/v5/public/funding-rate?instId={inst_id}",
                    timeout=10
                )
                if response.status_code == 200:
                    data = response.json()
                    if data.get("code") == "0" and data.get("data"):
                        fr = float(data["data"][0].get("fundingRate", 0))
                        funding_data[symbol]["okx"] = fr
        except Exception as e:
            logger.warning(f"Failed to fetch OKX funding rates: {e}")
    
    return funding_data


def calculate_top_arbitrage_opportunities(
    funding_data: dict[str, dict[str, float]],
    trade_amount: float = 10000.0
) -> list[ArbitrageOpportunity]:
    """
    Calculate top arbitrage opportunities by PNL.
    
    For each symbol, find the best long/short exchange pair with highest spread.
    """
    opportunities: list[ArbitrageOpportunity] = []
    
    for symbol, exchanges in funding_data.items():
        if len(exchanges) < 2:
            continue
        
        # Find best arbitrage pair (highest spread)
        exchange_list = list(exchanges.items())
        best_opportunity = None
        best_spread = 0
        
        for i, (ex_a, rate_a) in enumerate(exchange_list):
            for ex_b, rate_b in exchange_list[i+1:]:
                spread = abs(rate_a - rate_b)
                if spread > best_spread:
                    best_spread = spread
                    # Long on lower rate, short on higher rate
                    if rate_a < rate_b:
                        best_opportunity = (ex_a, ex_b, rate_a, rate_b)
                    else:
                        best_opportunity = (ex_b, ex_a, rate_b, rate_a)
        
        if best_opportunity:
            ex_long, ex_short, rate_long, rate_short = best_opportunity
            spread_fund = rate_short - rate_long
            pnl_usd = spread_fund * trade_amount * 2  # Both legs
            pnl_pct = (pnl_usd / (trade_amount * 2)) * 100
            
            opportunities.append(ArbitrageOpportunity(
                symbol=symbol,
                pnl_usd=pnl_usd,
                pnl_pct=pnl_pct,
                spread=spread_fund,
                long_exchange=ex_long,
                short_exchange=ex_short
            ))
    
    # Sort by PNL descending
    opportunities.sort(key=lambda x: x.pnl_usd, reverse=True)
    
    return opportunities


def get_common_symbols_from_exchanges(
    enabled_exchanges: list[str],
    max_symbols: int = 50
) -> set[str]:
    """Get symbols that exist on all enabled exchanges."""
    if len(enabled_exchanges) < 2:
        return set()
    
    supported: dict[str, set[str]] = {}
    
    # Fetch from each exchange
    if "binance" in enabled_exchanges:
        try:
            response = requests.get(
                "https://fapi.binance.com/fapi/v1/exchangeInfo",
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                symbols = set()
                for sym_info in data.get("symbols", []):
                    symbol = sym_info.get("symbol", "")
                    if symbol.endswith("USDT") and sym_info.get("status") == "TRADING":
                        base = symbol.replace("USDT", "")
                        symbols.add(f"{base}/USDT")
                supported["binance"] = symbols
                logger.info(f"Binance: {len(symbols)} symbols")
        except Exception as e:
            logger.warning(f"Failed to fetch Binance symbols: {e}")
    
    if "bybit" in enabled_exchanges:
        try:
            response = requests.get(
                "https://api.bybit.com/v5/market/instruments-info?category=linear",
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                if data.get("retCode") == 0:
                    symbols = set()
                    for inst in data.get("result", {}).get("list", []):
                        symbol = inst.get("symbol", "")
                        if symbol.endswith("USDT"):
                            base = symbol.replace("USDT", "")
                            symbols.add(f"{base}/USDT")
                    supported["bybit"] = symbols
                    logger.info(f"Bybit: {len(symbols)} symbols")
        except Exception as e:
            logger.warning(f"Failed to fetch Bybit symbols: {e}")
    
    if "okx" in enabled_exchanges:
        try:
            response = requests.get(
                "https://www.okx.com/api/v5/public/instruments?instType=SWAP",
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                if data.get("code") == "0":
                    symbols = set()
                    for inst in data.get("data", []):
                        inst_id = inst.get("instId", "")
                        if inst_id.endswith("-USDT-SWAP"):
                            base = inst_id.replace("-USDT-SWAP", "")
                            symbols.add(f"{base}/USDT")
                    supported["okx"] = symbols
                    logger.info(f"OKX: {len(symbols)} symbols")
        except Exception as e:
            logger.warning(f"Failed to fetch OKX symbols: {e}")
    
    # Find common symbols
    if not supported:
        return set()
    
    common = list(supported.values())[0].copy()
    for symbols in list(supported.values())[1:]:
        common &= symbols
    
    return set(list(common)[:max_symbols])


def add_top_symbols_by_pnl(
    config_path: Path,
    top_n: int = 10,
    max_total_symbols: int = 50
) -> tuple[int, list[str]]:
    """
    Add top N symbols by PNL to config.
    
    Args:
        config_path: Path to exchanges.yaml
        top_n: Number of top symbols to add (default: 10)
        max_total_symbols: Maximum total symbols allowed
    
    Returns:
        Tuple of (number_added, list_of_added_symbols)
    """
    # Load config
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    
    # Get enabled exchanges and current symbols
    enabled_exchanges = [ex["id"] for ex in config.get("exchanges", []) if ex.get("enabled", False)]
    current_symbols = set(config.get("symbols", []))
    trade_amount = config.get("trade_amount_per_leg", 10000.0)
    
    logger.info(f"Enabled exchanges: {enabled_exchanges}")
    logger.info(f"Current symbols: {len(current_symbols)}")
    
    if len(enabled_exchanges) < 2:
        logger.warning("Need at least 2 enabled exchanges for arbitrage")
        return 0, []
    
    # Get common symbols across exchanges
    logger.info("Fetching common symbols from exchanges...")
    common_symbols = get_common_symbols_from_exchanges(enabled_exchanges, max_symbols=100)
    logger.info(f"Common symbols: {len(common_symbols)}")
    
    if not common_symbols:
        logger.warning("No common symbols found across exchanges")
        return 0, []
    
    # Get funding rates and calculate PNL
    logger.info("Fetching funding rates...")
    funding_data = get_funding_rates_from_exchanges(list(common_symbols), enabled_exchanges)
    
    # Calculate top opportunities by PNL
    logger.info("Calculating top arbitrage opportunities...")
    opportunities = calculate_top_arbitrage_opportunities(funding_data, trade_amount)
    
    # Take top N by PNL
    top_opportunities = opportunities[:top_n]
    
    logger.info(f"Top {top_n} opportunities by PNL:")
    for i, opp in enumerate(top_opportunities, 1):
        logger.info(f"  {i}. {opp.symbol}: PNL=${opp.pnl_usd:.2f} ({opp.pnl_pct:.2f}%) "
                   f"Long {opp.long_exchange} / Short {opp.short_exchange}")
    
    # Extract symbols from top opportunities
    top_symbols = {opp.symbol for opp in top_opportunities}
    
    # Filter out already existing symbols
    symbols_to_add = top_symbols - current_symbols
    logger.info(f"New symbols to add: {len(symbols_to_add)}")
    
    # Check if adding would exceed limit
    if len(current_symbols) + len(symbols_to_add) > max_total_symbols:
        allowed = max_total_symbols - len(current_symbols)
        if allowed <= 0:
            logger.warning("Symbol limit reached, no new symbols added")
            return 0, []
        symbols_to_add = set(list(symbols_to_add)[:allowed])
    
    # Add symbols
    added_symbols = []
    for symbol in sorted(symbols_to_add):
        config["symbols"].append(symbol)
        added_symbols.append(symbol)
        logger.info(f"Added: {symbol}")
    
    # Save config
    with open(config_path, "w", encoding="utf-8") as f:
        yaml.dump(config, f, allow_unicode=True, sort_keys=False)
    
    logger.info(f"✅ Added {len(added_symbols)} top symbols by PNL")
    return len(added_symbols), added_symbols


def main() -> None:
    """Main entry point."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s"
    )
    
    config_path = Path("config/exchanges.yaml")
    
    logger.info("Starting top symbols discovery by PNL...")
    
    added_count, added_list = add_top_symbols_by_pnl(
        config_path,
        top_n=10,
        max_total_symbols=50
    )
    
    logger.info(f"Complete! Added {added_count} symbols:")
    for symbol in added_list:
        logger.info(f"  + {symbol}")
    

if __name__ == "__main__":
    main()
