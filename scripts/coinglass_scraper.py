"""CoinGlass FrArbitrage scraper using Playwright Async API."""

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright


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
        # Launch headless browser
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        try:
            # Navigate to CoinGlass FrArbitrage page
            print("Navigating to CoinGlass FrArbitrage...")
            await page.goto('https://www.coinglass.com/ru/FrArbitrage', 
                          wait_until='networkidle', 
                          timeout=60000)
            
            # Wait for table to load
            print("Waiting for table data...")
            await page.wait_for_timeout(5000)  # Additional wait for JS rendering
            
            # Extract symbols from data-row-key attributes
            rows = await page.query_selector_all('tr[data-row-key]')
            symbols_found = []
            
            for row in rows:
                data_row_key = await row.get_attribute('data-row-key')
                if data_row_key:
                    # Clean symbol (remove any special characters)
                    symbol = data_row_key.strip().upper()
                    if symbol and len(symbol) <= 10:
                        symbols_found.append(f"{symbol}/USDT")
            
            # Take top N
            result = symbols_found[:top_n]
            
            print(f"Found {len(symbols_found)} symbols, returning top {top_n}")
            print(f"   Symbols: {result}")
            
            return result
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
