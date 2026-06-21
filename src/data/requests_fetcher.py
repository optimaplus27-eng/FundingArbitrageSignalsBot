"""Direct REST fetcher using requests library (like OsEngine RestSharp)."""

from __future__ import annotations

import requests
import hmac
import hashlib
import time
import re
from datetime import datetime
from typing import Any

from src.data.exchange_registry import BITGET_API_SUCCESS_CODES
from src.data.funding_time import parse_timestamp, resolve_next_funding_time

from src.data.exceptions import DataSourceError
from src.data.models import DataSourceKind, NormalizedFundingData, ExchangeConfig


class RequestsFetcher:
    """REST fetcher using requests library with direct API calls."""

    # Universal symbol normalization patterns (applies to all exchanges)
    # Pattern for leverage tokens: 1000XXX (e.g., 1000SHIB, 1000PEPE, 1000ANYCOIN)
    LEVERAGE_TOKEN_PATTERN = re.compile(r"^1000[A-Z]+$")

    # Exchange-specific aliases (only for renamed coins)
    SYMBOL_ALIASES = {
        "MATIC": "POLYGON",  # MATIC renamed to POLYGON on some exchanges
    }

    def __init__(self, exchange_config: ExchangeConfig) -> None:
        self._config = exchange_config
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })

    @property
    def source_kind(self) -> DataSourceKind:
        return DataSourceKind.REST

    @staticmethod
    def normalize_symbol(base_symbol: str, exchange_id: str) -> str:
        """
        Normalize symbol for exchange-specific format.
        
        Handles universal patterns (leverage tokens) and exchange-specific aliases.
        
        Args:
            base_symbol: Symbol without /USDT (e.g., "BTC", "1000SHIB", "MATIC")
            exchange_id: Exchange identifier (binance, bybit, okx)
            
        Returns:
            Normalized symbol for the exchange
        """
        # Check for leverage token format: 1000XXX (universal pattern)
        if RequestsFetcher.LEVERAGE_TOKEN_PATTERN.match(base_symbol):
            # Already in correct format for all exchanges
            return base_symbol
        
        # Apply exchange-specific aliases
        if exchange_id == "bybit":
            return RequestsFetcher.SYMBOL_ALIASES.get(base_symbol, base_symbol)
        
        # Default: return as-is
        return base_symbol

    def fetch(
        self,
        exchange_id: str,
        symbols: list[str],
    ) -> list[NormalizedFundingData]:
        """Fetch funding rates using direct API calls."""
        if exchange_id == "binance":
            return self._fetch_binance(symbols)
        elif exchange_id == "bybit":
            return self._fetch_bybit(symbols)
        elif exchange_id == "okx":
            return self._fetch_okx(symbols)
        elif exchange_id == "bitget":
            return self._fetch_bitget(symbols)
        else:
            raise DataSourceError(f"Unsupported exchange: {exchange_id}")

    def _fetch_binance(self, symbols: list[str]) -> list[NormalizedFundingData]:
        """Fetch funding rates from Binance Futures API."""
        base_url = "https://fapi.binance.com"
        rows: list[NormalizedFundingData] = []

        for symbol in symbols:
            try:
                # Extract base symbol: BTC/USDT -> BTC
                base = symbol.split("/")[0]
                
                # Normalize for Binance (handles 1000XXX pattern)
                normalized = self.normalize_symbol(base, "binance")
                
                # Binance Futures requires symbol without slash: BTCUSDT
                market_symbol = normalized + "USDT"

                # Fetch funding rate
                response = self._session.get(
                    f"{base_url}/fapi/v1/premiumIndex",
                    params={"symbol": market_symbol},
                    timeout=10
                )
                
                if response.status_code != 200:
                    raise DataSourceError(f"Binance API error: {response.status_code} - {response.text}")

                data = response.json()

                row = NormalizedFundingData(
                    exchange_id="binance",
                    symbol=symbol,
                    funding_rate=float(data.get("lastFundingRate", 0)),
                    mark_price=float(data.get("markPrice", 0)),
                    source=self.source_kind,
                    funding_interval_minutes=480,  # 8 hours for Binance
                    next_funding_time=resolve_next_funding_time(
                        self._parse_next_funding_time(data),
                        480,
                    ),
                )
                rows.append(row)

            except Exception as e:
                raise DataSourceError(f"Failed to fetch {symbol} from Binance: {e}")

        return rows

    def _fetch_bybit(self, symbols: list[str]) -> list[NormalizedFundingData]:
        """Fetch funding rates from Bybit API."""
        base_url = "https://api.bybit.com"
        rows: list[NormalizedFundingData] = []
        import logging
        logger = logging.getLogger(__name__)

        for symbol in symbols:
            try:
                # Extract base symbol: BTC/USDT -> BTC
                base = symbol.split("/")[0]
                
                # Normalize for Bybit (handles 1000XXX pattern + aliases)
                normalized = self.normalize_symbol(base, "bybit")
                
                # Bybit requires symbol without slash: BTCUSDT
                bybit_symbol = normalized + "USDT"

                response = self._session.get(
                    f"{base_url}/v5/market/tickers",
                    params={"category": "linear", "symbol": bybit_symbol},
                    timeout=10
                )
                
                if response.status_code != 200:
                    logger.warning(f"Bybit API error for {symbol}: {response.status_code}")
                    continue

                data = response.json()

                if data.get("retCode") != 0 or not data.get("result", {}).get("list"):
                    logger.debug(f"Bybit no data for {symbol}")
                    continue

                result = data["result"]["list"][0]

                row = NormalizedFundingData(
                    exchange_id="bybit",
                    symbol=symbol,
                    funding_rate=float(result.get("fundingRate", 0)),
                    mark_price=float(result.get("indexPrice", 0)),
                    source=self.source_kind,
                    funding_interval_minutes=480,  # 8 hours
                    next_funding_time=resolve_next_funding_time(
                        self._parse_next_funding_time(result),
                        480,
                    ),
                )
                rows.append(row)

            except Exception as e:
                logger.warning(f"Failed to fetch {symbol} from Bybit: {e}")
                continue

        return rows

    def _fetch_okx(self, symbols: list[str]) -> list[NormalizedFundingData]:
        """Fetch funding rates from OKX API.
        
        Note: OKX has limited support for altcoins in futures.
        Uses whitelist of supported symbols.
        """
        base_url = "https://www.okx.com"
        rows: list[NormalizedFundingData] = []
        import logging
        logger = logging.getLogger(__name__)

        # OKX supported symbols whitelist (USDT perpetual swaps)
        # This is a curated list of symbols available on OKX
        okx_supported = {
            # Major coins
            "BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "AVAX", "DOT", "LINK", "MATIC",
            # Large cap
            "UNI", "ATOM", "LTC", "BCH", "ALGO", "FIL", "AAVE", "ETC", "NEAR", "APT",
            # Mid cap
            "ARB", "OP", "INJ", "SEI", "SUI", "TIA", "RUNE", "FTM", "XTZ", "SNX",
            # More symbols
            "PEPE", "SHIB", "FLR", "QNT", "MKR", "LDO", "GRT", "STX", "IMX", "RNDR"
        }
        
        # Check if any supported symbols are in the request
        has_supported = any(symbol.split("/")[0] in okx_supported for symbol in symbols)
        if not has_supported:
            # No supported symbols - return empty list silently
            return []
        
        for symbol in symbols:
            try:
                base = symbol.split("/")[0]
                
                # Skip unsupported symbols
                if base not in okx_supported:
                    logger.debug(f"OKX does not support {symbol} (not in whitelist)")
                    continue

                # Normalize for OKX (handles 1000XXX pattern)
                market_symbol = f"{self.normalize_symbol(base, 'okx')}-USD-SWAP"

                # Fetch funding rate history
                response = self._session.get(
                    f"{base_url}/api/v5/public/funding-rate",
                    params={"instId": market_symbol},
                    timeout=10
                )
                
                if response.status_code != 200:
                    logger.warning(f"OKX API error for {symbol}: {response.status_code}")
                    continue

                data = response.json()

                if data.get("code") != "0":
                    logger.debug(f"OKX no data for {symbol}: {data.get('msg')}")
                    continue

                result = data.get("data", [{}])[0]
                if not result:
                    logger.debug(f"OKX empty result for {symbol}")
                    continue

                # Fetch mark price from index-tickers endpoint
                mark_response = self._session.get(
                    f"{base_url}/api/v5/market/index-tickers",
                    params={"instId": base + "-USDT"},
                    timeout=10
                )
                
                mark_price = 0
                if mark_response.status_code == 200:
                    mark_data = mark_response.json()
                    if mark_data.get("code") == "0" and mark_data.get("data"):
                        mark_price = float(mark_data["data"][0].get("idxPx", 0))

                row = NormalizedFundingData(
                    exchange_id="okx",
                    symbol=symbol,
                    funding_rate=float(result.get("fundingRate", 0)),
                    mark_price=mark_price,
                    source=self.source_kind,
                    funding_interval_minutes=480,
                    next_funding_time=resolve_next_funding_time(
                        self._parse_next_funding_time(result),
                        480,
                    ),
                )
                rows.append(row)

            except Exception as e:
                logger.warning(f"Failed to fetch {symbol} from OKX: {e}")
                continue

        return rows

    def _parse_next_funding_time(self, data: dict[str, Any]) -> datetime | None:
        """Parse next funding time from exchange REST response."""
        for key in ("nextFundingTime", "nextFundTime", "fundingTime"):
            parsed = parse_timestamp(data.get(key))
            if parsed is not None:
                return parsed
        return None

    def _fetch_bitget(self, symbols: list[str]) -> list[NormalizedFundingData]:
        """Fetch funding rates from Bitget USDT-FUTURES (API v2 mix)."""
        base_url = "https://api.bitget.com"
        rows: list[NormalizedFundingData] = []
        import logging
        logger = logging.getLogger(__name__)

        for symbol in symbols:
            try:
                base = symbol.split("/")[0]
                market_symbol = self.normalize_symbol(base, "bitget") + "USDT"

                response = self._session.get(
                    f"{base_url}/api/v2/mix/market/ticker",
                    params={
                        "symbol": market_symbol,
                        "productType": "USDT-FUTURES",
                    },
                    timeout=10,
                )

                if response.status_code != 200:
                    logger.warning(
                        f"Bitget API error for {symbol}: {response.status_code}"
                    )
                    continue

                data = response.json()
                code = str(data.get("code", ""))
                payload = data.get("data")
                if code not in BITGET_API_SUCCESS_CODES or not payload:
                    logger.debug(
                        f"Bitget no data for {symbol}: code={code}, msg={data.get('msg')}"
                    )
                    continue

                result = payload[0] if isinstance(payload, list) else payload
                mark_raw = result.get("markPrice") or result.get("markPx") or result.get("lastPr")
                if mark_raw is None:
                    logger.debug(f"Bitget missing mark price for {symbol}")
                    continue

                row = NormalizedFundingData(
                    exchange_id="bitget",
                    symbol=symbol,
                    funding_rate=float(result.get("fundingRate", 0)),
                    mark_price=float(mark_raw),
                    source=self.source_kind,
                    funding_interval_minutes=480,
                    next_funding_time=resolve_next_funding_time(
                        self._parse_next_funding_time(result),
                        480,
                    ),
                )
                rows.append(row)

            except Exception as e:
                logger.warning(f"Failed to fetch {symbol} from Bitget: {e}")
                continue

        return rows


def fetch_funding_rates(exchange_id: str, symbols: list[str], config: ExchangeConfig | None = None) -> list[NormalizedFundingData]:
    """Convenience function to fetch funding rates."""
    if config is None:
        config = ExchangeConfig(
            id=exchange_id,
            name=exchange_id.capitalize(),
            enabled=True,
            priority=["rest"],
            default_commission=0.0005,
        )

    fetcher = RequestsFetcher(config)
    return fetcher.fetch(exchange_id, symbols)
