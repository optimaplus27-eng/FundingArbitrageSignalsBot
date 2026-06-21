"""Tests for CoinGlass funding rate fallback."""

import pytest
from datetime import datetime, timezone, timedelta

from src.data.fetchers import CoinGlassFundingFetcher
from src.data.exceptions import DataSourceError
from src.data.models import DataSourceKind


class TestCoinGlassFundingFetcher:
    """Test CoinGlassFundingFetcher functionality."""

    def test_source_kind_is_web(self):
        """Verify source kind is WEB (not REST or WebSocket)."""
        fetcher = CoinGlassFundingFetcher()
        assert fetcher.source_kind == DataSourceKind.WEB

    def test_cache_initially_empty(self):
        """Verify cache is empty on initialization."""
        fetcher = CoinGlassFundingFetcher()
        assert len(fetcher._cache) == 0

    def test_clear_cache(self):
        """Verify cache can be cleared."""
        fetcher = CoinGlassFundingFetcher()
        fetcher._cache["test"] = (1234567890, [])
        fetcher.clear_cache()
        assert len(fetcher._cache) == 0

    def test_parse_settlement_time_valid(self):
        """Test parsing valid settlement time string."""
        fetcher = CoinGlassFundingFetcher()
        
        # Test "00:06:26" format
        result = fetcher._parse_settlement("00:06:26")
        assert result is not None
        # Should be approximately 6 minutes 26 seconds from now
        expected_min = datetime.now(timezone.utc) + timedelta(minutes=6, seconds=26)
        diff = abs((result - expected_min).total_seconds())
        assert diff < 2  # Allow 2 second tolerance

    def test_parse_settlement_time_empty(self):
        """Test parsing empty settlement time."""
        fetcher = CoinGlassFundingFetcher()
        assert fetcher._parse_settlement("") is None
        assert fetcher._parse_settlement(None) is None

    def test_parse_settlement_time_invalid(self):
        """Test parsing invalid settlement time format."""
        fetcher = CoinGlassFundingFetcher()
        assert fetcher._parse_settlement("invalid") is None
        # Note: "25:99:99" is now rejected due to validation
        assert fetcher._parse_settlement("25:99:99") is None
        assert fetcher._parse_settlement("abc:def:ghi") is None


@pytest.mark.asyncio
async def test_fetch_returns_normalized_data():
    """Test that fetch returns properly normalized data."""
    # This test would require actual CoinGlass scraping
    # Skip in CI environment
    pytest.skip("Requires CoinGlass web scraping - skipped in CI")


@pytest.mark.asyncio
async def test_fetch_handles_empty_response():
    """Test that fetch raises DataSourceError on empty response."""
    # Mock the scraper to return empty
    import scripts.coinglass_scraper as coinglass_module
    original_parse = coinglass_module.parse_coinglass_funding_rates
    
    async def mock_parse(*args, **kwargs):
        return []
    
    coinglass_module.parse_coinglass_funding_rates = mock_parse
    
    try:
        fetcher = CoinGlassFundingFetcher()
        with pytest.raises(DataSourceError):
            await fetcher.fetch("binance", ["BTC/USDT"])
    finally:
        coinglass_module.parse_coinglass_funding_rates = original_parse
