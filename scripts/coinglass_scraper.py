"""CoinGlass FrArbitrage scraper using Playwright Async API."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)


@dataclass
class CoinGlassFundingRow:
    """Parsed funding data row from CoinGlass FrArbitrage."""
    symbol: str
    long_exchange: str
    short_exchange: str
    long_funding_rate: float
    short_funding_rate: float
    spread: float
    pnl_pct: float
    open_interest: float
    time_to_settlement: str


async def parse_coinglass_frarbitrage(top_n: int = 15) -> list[str]:
    """
    Parse CoinGlass FrArbitrage page using headless browser (async).
    
    Extracts symbols from the arbitrage table using Playwright for JS rendering.
    
    Args:
        top_n: Number of top symbols to extract
    
    Returns:
        List of normalized symbols (e.g., ["BTC/USDT", "ETH/USDT", ...])
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        try:
            print("Navigating to CoinGlass FrArbitrage...")
            await page.goto('https://www.coinglass.com/ru/FrArbitrage', 
                          wait_until='networkidle', 
                          timeout=60000)
            
            print("Waiting for table data...")
            await page.wait_for_timeout(5000)
            
            rows = await page.query_selector_all('tr[data-row-key]')
            symbols_found = []
            
            for row in rows:
                data_row_key = await row.get_attribute('data-row-key')
                if data_row_key:
                    symbol = data_row_key.strip().upper()
                    if symbol and len(symbol) <= 10:
                        symbols_found.append(f"{symbol}/USDT")
            
            result = symbols_found[:top_n]
            
            print(f"Found {len(symbols_found)} symbols, returning top {top_n}")
            print(f"   Symbols: {result}")
            
            return result
        finally:
            await browser.close()


async def parse_coinglass_funding_rates(
    symbols: list[str],
    top_n: int = 20
) -> list[CoinGlassFundingRow]:
    """
    Parse CoinGlass FrArbitrage page and extract funding rate data.
    
    Extracts arbitrage opportunities with funding rates, exchanges, and PNL.
    
    Args:
        symbols: List of symbols to filter (if empty, take all from table)
        top_n: Maximum number of rows to extract
    
    Returns:
        List of CoinGlassFundingRow with parsed funding data
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        try:
            logger.info("Navigating to CoinGlass FrArbitrage for funding rates...")
            await page.goto('https://www.coinglass.com/ru/FrArbitrage', 
                          wait_until='networkidle', 
                          timeout=60000)
            
            logger.info("Waiting for table data to render...")
            await page.wait_for_timeout(5000)
            
            # Wait for table rows
            await page.wait_for_selector('tr[data-row-key]', timeout=10000)
            rows = await page.query_selector_all('tr[data-row-key]')
            
            results: list[CoinGlassFundingRow] = []
            
            for row in rows:
                try:
                    # Get symbol from data-row-key
                    data_row_key = await row.get_attribute('data-row-key')
                    if not data_row_key:
                        continue
                    
                    symbol = data_row_key.strip().upper()
                    
                    # Filter by requested symbols if provided
                    if symbols and symbol not in symbols:
                        continue
                    
                    # Extract text content from cells
                    cells = await row.query_selector_all('td')
                    if len(cells) < 7:
                        continue
                    
                    # Get cell texts
                    cell_texts = []
                    for cell in cells:
                        text = await cell.text_content()
                        cell_texts.append(text.strip() if text else "")
                    
                    # Parse Portfolio column (Long/Short exchanges)
                    portfolio_text = cell_texts[2] if len(cell_texts) > 2 else ""
                    long_exchange = ""
                    short_exchange = ""
                    
                    if "Long" in portfolio_text and "Short" in portfolio_text:
                        # Extract exchange names from portfolio text
                        parts = portfolio_text.split()
                        for i, part in enumerate(parts):
                            if part.lower() == "long" and i + 1 < len(parts):
                                long_exchange = parts[i + 1].lower()
                            elif part.lower() == "short" and i + 1 < len(parts):
                                short_exchange = parts[i + 1].lower()
                    
                    # Parse APR/PNL %
                    pnl_pct_str = cell_texts[3] if len(cell_texts) > 3 else "0"
                    try:
                        pnl_pct = float(pnl_pct_str.replace('%', '').strip())
                    except ValueError:
                        pnl_pct = 0.0
                    
                    # Parse Net Funding Rate (long rate)
                    net_funding_str = cell_texts[4] if len(cell_texts) > 4 else "0"
                    try:
                        net_funding = float(net_funding_str.replace('%', '').strip()) / 100
                    except ValueError:
                        net_funding = 0.0
                    
                    # Parse Spread Rate
                    spread_str = cell_texts[5] if len(cell_texts) > 5 else "0"
                    try:
                        spread = float(spread_str.replace('%', '').strip()) / 100
                    except ValueError:
                        spread = 0.0
                    
                    # Calculate funding rates from spread
                    # spread = short_rate - long_rate
                    # net_funding ≈ (short_rate - long_rate) / 2 * position_value
                    # Simplified: long_rate = -spread/2, short_rate = spread/2
                    long_funding_rate = -spread / 2
                    short_funding_rate = spread / 2
                    
                    # Parse Open Interest
                    oi_str = cell_texts[6] if len(cell_texts) > 6 else "0"
                    try:
                        oi_value = oi_str.replace('$', '').replace('M', '').replace('B', '').strip()
                        if 'B' in oi_str:
                            open_interest = float(oi_value) * 1e9
                        elif 'M' in oi_str:
                            open_interest = float(oi_value) * 1e6
                        else:
                            open_interest = float(oi_value)
                    except ValueError:
                        open_interest = 0.0
                    
                    # Parse Settlement time
                    settlement = cell_texts[7] if len(cell_texts) > 7 else ""
                    
                    results.append(CoinGlassFundingRow(
                        symbol=f"{symbol}/USDT" if "/" not in symbol else symbol,
                        long_exchange=long_exchange,
                        short_exchange=short_exchange,
                        long_funding_rate=long_funding_rate,
                        short_funding_rate=short_funding_rate,
                        spread=spread,
                        pnl_pct=pnl_pct,
                        open_interest=open_interest,
                        time_to_settlement=settlement
                    ))
                    
                    if len(results) >= top_n:
                        break
                        
                except Exception as e:
                    logger.warning(f"Failed to parse row: {e}")
                    continue
            
            logger.info(f"Extracted {len(results)} funding rate rows from CoinGlass")
            return results
            
        except Exception as e:
            logger.error(f"CoinGlass parsing failed: {e}")
            return []
        finally:
            await browser.close()

async def main():
    """Main entry point."""
    print("="*60)
    print("CoinGlass FrArbitrage Scraper")
    print("="*60)
    
    symbols = await parse_coinglass_frarbitrage(top_n=15)
    
    if symbols:
        print(f"\nSuccess! Extracted {len(symbols)} symbols:")
        for i, sym in enumerate(symbols, 1):
            print(f"   {i:2d}. {sym}")
    else:
        print("\nFailed to extract symbols")


if __name__ == "__main__":
    asyncio.run(main())
