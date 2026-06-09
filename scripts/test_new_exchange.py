"""Test script for new exchange integration."""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from src.data.models import ExchangeConfig
from src.data.requests_fetcher import RequestsFetcher

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


async def test_new_exchange(
    exchange_id: str,
    exchange_name: str,
    api_key: str,
    api_secret: str,
    api_passphrase: str | None = None,
    symbols: list[str] | None = None,
    commission: float = 0.0001,
) -> bool:
    """
    Test fetching funding data from a new exchange.
    
    Args:
        exchange_id: Exchange identifier (e.g., "kucoin", "deribit")
        exchange_name: Display name (e.g., "KuCoin", "Deribit")
        api_key: API key
        api_secret: API secret
        api_passphrase: API passphrase (if required)
        symbols: List of symbols to test (default: BTC, ETH, SOL)
        commission: Trading commission rate
    
    Returns:
        True if test passed, False otherwise
    """
    if symbols is None:
        symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    
    logger.info(f"Testing {exchange_name} integration...")
    logger.info(f"Exchange ID: {exchange_id}")
    logger.info(f"Test symbols: {symbols}")
    
    # Create config
    config = ExchangeConfig(
        id=exchange_id,
        name=exchange_name,
        enabled=True,
        priority=["rest"],
        default_commission=commission,
        commission=commission,
        api_key=api_key,
        api_secret=api_secret,
        api_passphrase=api_passphrase,
    )
    
    try:
        # Create fetcher
        fetcher = RequestsFetcher(config)
        
        # Fetch data (sync call wrapped in async)
        results = await asyncio.to_thread(fetcher.fetch, exchange_id, symbols)
        
        # Validate results
        if not results:
            logger.error(f"❌ No data fetched from {exchange_name}")
            return False
        
        logger.info(f"✅ Fetched {len(results)} symbols:")
        for result in results:
            logger.info(f"   {result.symbol}: FR={result.funding_rate:.6f}, "
                       f"MP={result.mark_price:.2f}")
        
        # Check for expected symbols
        fetched_symbols = {r.symbol for r in results}
        missing = set(symbols) - fetched_symbols
        if missing:
            logger.warning(f"⚠️  Missing symbols: {missing}")
        
        logger.info(f"✅ {exchange_name} test PASSED")
        return True
        
    except Exception as e:
        logger.exception(f"❌ {exchange_name} test FAILED: {e}")
        return False


def load_exchange_from_env() -> dict:
    """Load exchange config from environment variables."""
    return {
        "exchange_id": os.getenv("EXCHANGE_ID", ""),
        "exchange_name": os.getenv("EXCHANGE_NAME", ""),
        "api_key": os.getenv("EXCHANGE_API_KEY", ""),
        "api_secret": os.getenv("EXCHANGE_API_SECRET", ""),
        "api_passphrase": os.getenv("EXCHANGE_API_PASSPHRASE"),
        "commission": float(os.getenv("EXCHANGE_COMMISSION", "0.0001")),
    }


async def main():
    """Run tests for new exchange."""
    # Load config from environment or use defaults
    config = load_exchange_from_env()
    
    if not config["exchange_id"]:
        logger.error("No exchange config found. Set env vars or edit this script.")
        logger.info("Example:")
        logger.info("  $env:EXCHANGE_ID='kucoin'")
        logger.info("  $env:EXCHANGE_NAME='KuCoin'")
        logger.info("  $env:EXCHANGE_API_KEY='your_key'")
        logger.info("  $env:EXCHANGE_API_SECRET='your_secret'")
        logger.info("  python scripts/test_new_exchange.py")
        return
    
    # Run test
    success = await test_new_exchange(
        exchange_id=config["exchange_id"],
        exchange_name=config["exchange_name"],
        api_key=config["api_key"],
        api_secret=config["api_secret"],
        api_passphrase=config["api_passphrase"],
        commission=config["commission"],
    )
    
    if success:
        print("\n✅ All tests passed! Ready to integrate.")
        print("\nNext steps:")
        print("1. Add _fetch_{exchange_id}() to src/data/requests_fetcher.py")
        print("2. Add config to config/exchanges.yaml")
        print("3. Run: python main.py --run-once")
    else:
        print("\n❌ Tests failed. Check logs above.")


if __name__ == "__main__":
    asyncio.run(main())
