"""Fallback adapter: manages multiple fetchers with fallback chain."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import yaml

from src.data.exceptions import DataSourceError
from src.data.fetchers import (
    APIRESTFetcher,
    BaseFetcher,
    CoinGlassFundingFetcher,
    CustomFetcher,
    DefaultRESTFetcher,
    DefaultWSFetcher,
)
from src.data.models import DataSourceKind, ExchangeConfig, NormalizedFundingData, DEFAULT_SYMBOLS
from src.data.requests_fetcher import RequestsFetcher

logger = logging.getLogger(__name__)

FetchFn = Callable[[str, str], Awaitable[list[NormalizedFundingData]]]


@dataclass
class ExchangeStatus:
    """Status of an exchange connection."""
    exchange_id: str
    active_source: DataSourceKind | None = None
    indicator: str = "RED"  # RED, YELLOW, GREEN
    last_error: str | None = None
    history: dict[str, str] = field(default_factory=dict)

    def update(self, source: DataSourceKind | None, error: str | None = None) -> None:
        """Update status based on connection state."""
        if source is not None:
            self.active_source = source
            self.indicator = "GREEN" if source == DataSourceKind.REST else "YELLOW"
            self.history[source.value] = "ok"
            self.last_error = None
        else:
            self.indicator = "RED"
            self.last_error = error


class FallbackAdapter:
    """Coordinates fetchers with automatic fallback on failure."""

    def __init__(
        self,
        exchanges: list[ExchangeConfig],
        *,
        symbols: list[str] | None = None,
        fetchers: list[BaseFetcher] | None = None,
        rest_fetcher: FetchFn | None = None,
        websocket_fetcher: FetchFn | None = None,
        web_fetcher: FetchFn | None = None,
    ) -> None:
        self._exchanges = {ex.id: ex for ex in exchanges}
        self._symbols = list(symbols or DEFAULT_SYMBOLS)
        self._status: dict[str, ExchangeStatus] = {
            ex.id: ExchangeStatus(exchange_id=ex.id) for ex in exchanges
        }

        if fetchers is not None:
            self._fetchers = fetchers
        elif rest_fetcher or websocket_fetcher or web_fetcher:
            self._fetchers = self._build_fetchers_from_funcs(
                rest_fetcher, websocket_fetcher, web_fetcher
            )
        else:
            self._fetchers = self._default_fetchers()

        # Build kind-to-fetcher mapping (for backward compatibility with tests)
        # For multiple fetchers of same kind (APIRESTFetcher per exchange), we iterate through list
        self._fetchers_by_kind = {}
        for fetcher in self._fetchers:
            if fetcher.source_kind not in self._fetchers_by_kind:
                self._fetchers_by_kind[fetcher.source_kind] = fetcher

    @staticmethod
    def _build_fetchers_from_funcs(
        rest_fetcher: FetchFn | None,
        websocket_fetcher: FetchFn | None,
        web_fetcher: FetchFn | None,
    ) -> list[BaseFetcher]:
        """Convert old-style fetch functions to BaseFetcher instances."""
        result = []
        if rest_fetcher:
            result.append(CustomFetcher(rest_fetcher, DataSourceKind.REST, is_per_symbol=True))
        if websocket_fetcher:
            result.append(CustomFetcher(websocket_fetcher, DataSourceKind.WEBSOCKET, is_per_symbol=True))
        if web_fetcher:
            result.append(CustomFetcher(web_fetcher, DataSourceKind.WEB, is_per_symbol=True))
        return result if result else [DefaultRESTFetcher(), DefaultWSFetcher()]

    @classmethod
    def from_yaml(cls, path: str) -> FallbackAdapter:
        from src.utils.config_manager import ConfigManager, SymbolConfig
        
        # Skip security check - it was already done at startup in main.py
        manager = ConfigManager(path, skip_security_check=True)
        config = manager.load()
        
        # Get symbols - handle both old list format and new SymbolConfig format
        if isinstance(config.symbols, SymbolConfig):
            symbols = config.symbols.all_symbols
        elif isinstance(config.symbols, list):
            symbols = config.symbols
        else:
            symbols = DEFAULT_SYMBOLS
        
        configs = config.exchanges
        
        # Create APIRESTFetcher for each exchange with API credentials
        rest_fetchers = []
        for config_item in configs:
            rest_fetchers.append(APIRESTFetcher(config_item))
        
        # Build fetchers list: APIRESTFetchers + DefaultWSFetcher + CoinGlassFundingFetcher (fallback)
        all_fetchers = [*rest_fetchers, DefaultWSFetcher(), CoinGlassFundingFetcher()]
        
        return cls(configs, symbols=symbols, fetchers=all_fetchers)

    def _build_fetchers_from_funcs(self, rest_fn, ws_fn, web_fn):
        """Convert old-style fetch functions to BaseFetcher instances."""
        result = []
        if rest_fn:
            result.append(CustomFetcher(rest_fn, DataSourceKind.REST, is_per_symbol=True))
        if ws_fn:
            result.append(CustomFetcher(ws_fn, DataSourceKind.WEBSOCKET, is_per_symbol=True))
        if web_fn:
            result.append(CustomFetcher(web_fn, DataSourceKind.WEB, is_per_symbol=True))
        return result if result else [DefaultRESTFetcher(), DefaultWSFetcher()]

    def _iter_priority_fetchers(self, config: ExchangeConfig) -> list[BaseFetcher]:
        result: list[BaseFetcher] = []
        for kind in (DataSourceKind(name) for name in config.priority):
            if kind not in self._fetchers_by_kind:
                continue

            # For REST fetcher: check for custom fetcher first (for tests), then APIRESTFetcher
            if kind == DataSourceKind.REST:
                custom_fetcher = self._fetchers_by_kind.get(kind)
                if isinstance(custom_fetcher, CustomFetcher):
                    # Use custom fetcher for tests
                    result.append(custom_fetcher)
                else:
                    # Find matching APIRESTFetcher for this exchange
                    for fetcher in self._fetchers:
                        if isinstance(fetcher, APIRESTFetcher):
                            # Check if this fetcher is for the current exchange
                            if getattr(fetcher, '_config', None) and fetcher._config.id == config.id:
                                result.append(fetcher)
                                break
                    else:
                        # Fallback to DefaultRESTFetcher if no APIRESTFetcher found
                        market_type = getattr(config, 'market_type', 'futures')
                        result.append(DefaultRESTFetcher(market_type=market_type))
                continue

            # For WebSocket fetcher, create per-exchange configured instance
            if kind == DataSourceKind.WEBSOCKET and isinstance(self._fetchers_by_kind[kind], DefaultWSFetcher):
                prototype = self._fetchers_by_kind[kind]
                ws = DefaultWSFetcher(
                    concurrency=getattr(config, "ws_concurrency", 10),
                    timeout=getattr(config, "ws_timeout", 5.0),
                    retries=getattr(config, "ws_retries", 2),
                    backoff_base=getattr(config, "ws_backoff_base", 0.5),
                    dynamic=getattr(config, "ws_dynamic", True),
                    max_concurrency=getattr(config, "ws_max_concurrency", None),
                    scale_up_threshold=getattr(config, "ws_scale_up_threshold", 0.05),
                    scale_down_idle=getattr(config, "ws_scale_down_idle", 5.0),
                )
                result.append(ws)
            else:
                result.append(self._fetchers_by_kind[kind])
        
        # Add CoinGlassFundingFetcher as final fallback (after REST and WebSocket)
        for fetcher in self._fetchers:
            if isinstance(fetcher, CoinGlassFundingFetcher):
                result.append(fetcher)
                break
        
        return result

    @property
    def symbols(self) -> list[str]:
        return list(self._symbols)

    def reload_from_config(self, config: Any) -> None:
        """Apply exchange list, credentials, and symbols from saved config."""
        self._exchanges = {ex.id: ex for ex in config.exchanges}
        for ex in config.exchanges:
            if ex.id not in self._status:
                self._status[ex.id] = ExchangeStatus(exchange_id=ex.id)
        for ex_id in list(self._status):
            if ex_id not in self._exchanges:
                del self._status[ex_id]

        symbols = getattr(config, "all_symbols", None) or []
        if symbols:
            self._symbols = list(symbols)

        custom_fetchers = [f for f in self._fetchers if isinstance(f, CustomFetcher)]
        if custom_fetchers:
            return

        rest_fetchers = [APIRESTFetcher(ex) for ex in config.exchanges]
        ws_fetcher = next(
            (f for f in self._fetchers if isinstance(f, DefaultWSFetcher)),
            DefaultWSFetcher(),
        )
        cg_fetcher = next(
            (f for f in self._fetchers if isinstance(f, CoinGlassFundingFetcher)),
            CoinGlassFundingFetcher(),
        )
        self._fetchers = [*rest_fetchers, ws_fetcher, cg_fetcher]
        self._fetchers_by_kind = {}
        for fetcher in self._fetchers:
            if fetcher.source_kind not in self._fetchers_by_kind:
                self._fetchers_by_kind[fetcher.source_kind] = fetcher

    def set_symbols(self, symbols: list[str] | Any) -> None:
        """Set symbols list. Accepts list[str] or SymbolConfig for backward compatibility."""
        from src.utils.config_manager import SymbolConfig
        
        if isinstance(symbols, SymbolConfig):
            cleaned = symbols.all_symbols
        elif isinstance(symbols, list):
            cleaned = [s.strip().upper() for s in symbols if s and s.strip()]
        else:
            raise ValueError("symbols must be list[str] or SymbolConfig")
        
        if not cleaned:
            msg = "symbols must not be empty"
            raise ValueError(msg)
        self._symbols = cleaned

    def normalize_symbol_for_exchange(self, exchange_id: str, symbol: str) -> str:
        """Нормализовать символ в формат конкретной биржи.
        
        Входной символ ожидается в стандартном формате BTC/USDT.
        Возвращает символ в формате, используемом биржей.
        """
        config = self._exchanges.get(exchange_id)
        if not config:
            return symbol
        
        # Обратная нормализация: из BTC/USDT в формат биржи
        if "/" not in symbol:
            return symbol
        
        base = symbol.split("/")[0]
        
        if config.symbol_format == "/USDT":
            return f"{base}/USDT"
        elif config.symbol_format == "-USDT":
            return f"{base}-USDT"
        elif config.symbol_format == "USDT":
            return f"{base}USDT"
        elif config.symbol_format == ".USDT.P":
            return f"{base}-USDT.P"
        
        return symbol

    def get_status(self, exchange_id: str) -> ExchangeStatus:
        return self._status[exchange_id]

    def all_statuses(self) -> dict[str, ExchangeStatus]:
        return dict(self._status)

    @staticmethod
    def _default_fetchers() -> list[BaseFetcher]:
        """Default fetcher chain: REST -> WebSocket."""
        return [
            DefaultRESTFetcher(),
            DefaultWSFetcher(),
        ]

    async def fetch(self, exchange_id: str, symbol: str = "BTC/USDT") -> NormalizedFundingData:
        """Fetch single symbol using fallback chain."""
        rows = await self.fetch_many(exchange_id, [symbol])
        if not rows:
            msg = f"No data fetched for {exchange_id}/{symbol} - symbol may not be supported"
            raise DataSourceError(msg)
        return rows[0]

    async def fetch_many(self, exchange_id: str, symbols: list[str]) -> list[NormalizedFundingData]:
        """Fetch multiple symbols using configured fetchers with fallback.
        
        Gracefully handles symbols not supported on this exchange.
        Returns data for whatever symbols are available.
        
        Uses CoinGlass as fallback when API returns funding_rate=0 or empty data.
        """
        config = self._exchanges.get(exchange_id)
        if config is None or not config.enabled:
            return []
        status = self._status[exchange_id]
        last_err: str | None = None
        had_success = False
        
        remaining = list(symbols)
        results: list[NormalizedFundingData] = []

        for fetcher in self._iter_priority_fetchers(config):
            if not remaining:
                break
            try:
                rows = await fetcher.fetch(exchange_id, remaining)
                if rows:
                    # Check if funding rates are zero (need CoinGlass fallback)
                    zero_rate_symbols = self._find_zero_funding_symbols(rows)
                    
                    if zero_rate_symbols and self._should_use_coinglass(rows):
                        # Try CoinGlass for symbols with zero funding rates
                        logger.debug(
                            f"Detected {len(zero_rate_symbols)} symbols with zero funding, "
                            f"trying CoinGlass fallback"
                        )
                        coinglass_rows = await self._fetch_from_coinglass(
                            exchange_id, zero_rate_symbols
                        )
                        if coinglass_rows:
                            # Replace zero-rate rows with CoinGlass data
                            rows = self._merge_coinglass_rows(rows, coinglass_rows)
                    
                    results.extend(rows)
                    fetched = {r.symbol for r in rows}
                    remaining = [s for s in remaining if s not in fetched]
                    status.update(fetcher.source_kind)
                    had_success = True
                elif not rows and fetcher.source_kind == DataSourceKind.REST:
                    # REST returned empty list - this might mean no supported symbols
                    # This is OK - exchange may not support these symbols
                    # Update status to show REST is working (even if no data)
                    status.update(fetcher.source_kind)
                    had_success = True  # REST is functional, even if no symbols match
                    logger.debug(f"REST fetch returned no data for {exchange_id}/{len(remaining)} symbols - may not be supported")
            except (DataSourceError, OSError, TimeoutError, asyncio.TimeoutError) as exc:
                last_err = str(exc)
                logger.debug(
                    f"fetcher_failed (non-fatal)",
                    extra={
                        "exchange": exchange_id,
                        "fetcher": fetcher.__class__.__name__,
                        "error": last_err,
                    },
                )
                status.history[fetcher.source_kind.value] = f"fail: {last_err}"
                continue

        # Don't fail if some symbols are not supported on this exchange
        # Just log and continue with what we have
        if remaining:
            logger.debug(f"Exchange {exchange_id} does not support {len(remaining)} symbols: {remaining[:5]}...")
        
        # Update status: green/yellow if success, red if all failed
        if had_success:
            # Status already updated in the success path
            pass
        elif last_err:
            status.update(None, last_err)
        else:
            # No data, no error - exchange may not support these symbols
            # Keep existing status or set to YELLOW (functional but no data)
            if status.indicator == "RED":
                status.indicator = "YELLOW"
            logger.debug(f"No data for {exchange_id} - symbols may not not be supported")

        return results

    @staticmethod
    def _find_zero_funding_symbols(rows: list[NormalizedFundingData]) -> list[str]:
        """Find symbols with zero or near-zero funding rates."""
        zero_symbols = []
        for row in rows:
            # Consider funding_rate=0 or very small (< 0.00001 = 0.001%) as "zero"
            if abs(row.funding_rate) < 0.00001:
                zero_symbols.append(row.symbol)
        return zero_symbols

    @staticmethod
    def _should_use_coinglass(rows: list[NormalizedFundingData]) -> bool:
        """Check if CoinGlass fallback should be used.
        
        Use CoinGlass when:
        - Most symbols have zero funding rates (>50%)
        - OR all symbols have the same funding rate (suspicious)
        """
        if not rows:
            return False
        
        zero_count = sum(1 for r in rows if abs(r.funding_rate) < 0.00001)
        zero_ratio = zero_count / len(rows)
        
        # Use CoinGlass if more than 50% symbols have zero funding
        if zero_ratio > 0.5:
            return True
        
        # Use CoinGlass if all rates are identical (suspicious)
        unique_rates = {r.funding_rate for r in rows}
        if len(unique_rates) == 1 and 0.0 in unique_rates:
            return True
        
        return False

    async def _fetch_from_coinglass(
        self,
        exchange_id: str,
        symbols: list[str],
    ) -> list[NormalizedFundingData]:
        """Fetch funding rates from CoinGlass for specific symbols."""
        coinglass_fetcher = CoinGlassFundingFetcher()
        try:
            return await coinglass_fetcher.fetch(exchange_id, symbols)
        except Exception as e:
            logger.debug(f"CoinGlass fallback failed for {exchange_id}: {e}")
            return []
        
    @staticmethod
    def _merge_coinglass_rows(
        original: list[NormalizedFundingData],
        coinglass: list[NormalizedFundingData],
    ) -> list[NormalizedFundingData]:
        """Merge CoinGlass rows into original data, replacing zero-rate symbols."""
        coinglass_by_symbol = {r.symbol: r for r in coinglass}
        result = []
        
        for row in original:
            if row.symbol in coinglass_by_symbol:
                cg_row = coinglass_by_symbol[row.symbol]
                # Use CoinGlass funding rate but keep original mark_price if available
                merged = NormalizedFundingData(
                    exchange_id=row.exchange_id,
                    symbol=row.symbol,
                    funding_rate=cg_row.funding_rate,
                    mark_price=row.mark_price if row.mark_price > 0 else cg_row.mark_price,
                    open_interest=row.open_interest or cg_row.open_interest,
                    volume_24h=row.volume_24h or cg_row.volume_24h,
                    source=cg_row.source,
                    funding_interval_minutes=row.funding_interval_minutes,
                    next_funding_time=cg_row.next_funding_time or row.next_funding_time,
                )
                result.append(merged)
            else:
                result.append(row)
        
        return result

    async def fetch_all_enabled(
        self,
        symbols: list[str] | None = None,
    ) -> list[NormalizedFundingData]:
        """Fetch all symbols across enabled exchanges in parallel.
        
        Gracefully handles exchanges that don't support some symbols.
        Returns data for whatever symbols are available on 2+ exchanges.
        """
        syms = symbols or self._symbols
        tasks = [
            self.fetch_many(ex_id, syms)
            for ex_id, cfg in self._exchanges.items()
            if cfg.enabled
        ]
        if not tasks:
            return []
        
        # Use gather with return_exceptions to handle partial failures
        batches = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions and empty results
        results = []
        for batch in batches:
            if isinstance(batch, Exception):
                logger.debug(f"Exchange fetch failed (non-fatal): {batch}")
                continue
            results.extend(batch)
        
        return results
