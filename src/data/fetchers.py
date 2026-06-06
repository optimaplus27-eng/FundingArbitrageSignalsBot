"""Abstract fetchers and concrete implementations for funding data sources."""

from __future__ import annotations

import asyncio
import logging
import time
import inspect
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from src.data.exceptions import DataSourceError
from src.data.models import DataSourceKind, NormalizedFundingData, ExchangeConfig

logger = logging.getLogger(__name__)


class BaseFetcher(ABC):
    """Abstract base for multi-symbol funding data fetchers."""

    @abstractmethod
    async def fetch(
        self,
        exchange_id: str,
        symbols: list[str],
    ) -> list[NormalizedFundingData]:
        """Fetch funding data for multiple symbols. Each impl decides batch vs single."""
        ...

    @property
    @abstractmethod
    def source_kind(self) -> DataSourceKind:
        """DataSourceKind that this fetcher produces."""
        ...


class APIRESTFetcher(BaseFetcher):
    """REST fetcher using CCXT with API credentials from ExchangeConfig."""

    def __init__(self, exchange_config: ExchangeConfig) -> None:
        self._config = exchange_config

    @property
    def source_kind(self) -> DataSourceKind:
        return DataSourceKind.REST

    async def fetch(
        self,
        exchange_id: str,
        symbols: list[str],
    ) -> list[NormalizedFundingData]:
        """Fetch funding rates with API credentials if configured."""
        import ccxt.async_support as ccxt_async

        exchange_class = getattr(ccxt_async, exchange_id, None)
        if exchange_class is None:
            raise DataSourceError(f"ccxt has no class for {exchange_id}")

        # Build config with API credentials
        config: dict[str, Any] = {
            "enableRateLimit": True,
            "options": self._get_exchange_options(exchange_id),
        }
        
        # Add API credentials if configured
        if self._config.api_key and self._config.api_secret:
            config["apiKey"] = self._config.api_key
            config["secret"] = self._config.api_secret
            # OKX requires passphrase
            if hasattr(self._config, 'api_passphrase') and self._config.api_passphrase:
                config["password"] = self._config.api_passphrase
        
        # Add custom API URL if configured
        if self._config.api_url:
            if "urls" not in config:
                config["urls"] = {}
            config["urls"]["api"] = self._config.api_url

        exchange: Any = exchange_class(config)
        try:
            await exchange.load_markets()
            
            # Convert symbols to exchange-specific format
            exchange_symbols = [self._to_exchange_symbol(exchange_id, exchange, sym) for sym in symbols]
            
            # Check if exchange supports futures funding rates
            if not exchange.has.get("fetchFundingRates", False):
                if not exchange.has.get("fetchFundingRate", False):
                    raise DataSourceError(f"fetchFundingRates not supported by {exchange_id}")

            # Fetch funding rates
            logger.info(f"fetching_funding_rates", extra={"exchange": exchange_id, "symbols": exchange_symbols})
            payload = await exchange.fetch_funding_rates(exchange_symbols)
            items: list[dict[str, Any]]
            if isinstance(payload, dict):
                items = list(payload.values())
            elif isinstance(payload, list):
                items = payload
            else:
                raise DataSourceError("unexpected fetchFundingRates payload")

            rows: list[NormalizedFundingData] = []
            for item in items:
                row = self._parse_item(exchange_id, item, exchange)
                if row is not None and row.symbol in symbols:
                    rows.append(row)
            
            if not rows:
                logger.warning(f"no_matching_symbols", extra={"exchange": exchange_id, "requested": symbols})
                raise DataSourceError("REST batch returned no matching symbols")
            
            logger.info(f"fetch_complete", extra={"exchange": exchange_id, "fetched": len(rows)})
            return rows
        except Exception as exc:
            logger.error(f"API fetch failed for {exchange_id}: {exc}")
            raise DataSourceError(f"API fetch failed: {exc}")
        finally:
            await exchange.close()

    def _get_exchange_options(self, exchange_id: str) -> dict:
        """Get exchange-specific CCXT options for futures."""
        market_type = getattr(self._config, 'market_type', 'futures')
        
        # Exchange-specific options
        options = {
            "defaultType": "swap" if market_type == "futures" else market_type,
        }
        
        # Specific exchange configurations
        if exchange_id == "binance":
            options.update({
                "defaultType": "future",
                "warnOnFuturesOperations": False,
            })
        elif exchange_id == "bybit":
            options.update({
                "defaultType": "swap",
                "warnOnFuturesOperations": False,
            })
        elif exchange_id == "okx":
            options.update({
                "defaultType": "swap",
                "warnOnFuturesOperations": False,
            })
        elif exchange_id == "bitget":
            options.update({
                "defaultType": "swap",
                "warnOnFuturesOperations": False,
            })
        
        return options

    def _to_exchange_symbol(self, exchange_id: str, exchange: Any, symbol: str) -> str:
        """Convert standard BTC/USDT format to exchange-specific symbol."""
        try:
            # Try to find market and get its ID
            market = exchange.market(symbol)
            return market["id"]
        except Exception:
            # Fallback: try common conversions
            if exchange_id == "bybit":
                # Bybit: BTC/USDT -> BTCUSDT
                return symbol.replace("/", "")
            elif exchange_id == "okx":
                # OKX: BTC/USDT -> BTC-USDT-SWAP
                base = symbol.split("/")[0]
                return f"{base}-USDT-SWAP"
            elif exchange_id == "bitget":
                # BitGet: BTC/USDT -> BTCUSDT
                return symbol.replace("/", "")
            # Default: return as-is
            return symbol

    def _parse_item(
        self,
        exchange_id: str,
        item: dict[str, Any],
        exchange: Any,
    ) -> NormalizedFundingData | None:
        raw_symbol = str(item.get("symbol") or item.get("pair") or "")
        if not raw_symbol:
            return None
        try:
            # Try to convert back to standard format
            market = exchange.market(raw_symbol)
            unified = str(market.get("symbol") or raw_symbol)
        except (KeyError, TypeError):
            # Fallback: try common patterns
            if ":" in raw_symbol:
                unified = raw_symbol.split(":")[0].replace("-", "/") + "/USDT"
            elif "-" in raw_symbol and "USDT" in raw_symbol:
                base = raw_symbol.split("-")[0]
                unified = f"{base}/USDT"
            else:
                unified = raw_symbol.replace("USDT", "/USDT").replace("-SWAP", "")
        
        rate = float(item.get("fundingRate") or item.get("funding_rate") or 0.0)
        mark = float(item.get("markPrice") or item.get("mark_price") or item.get("indexPrice") or 0.0)
        if mark <= 0:
            return None
        
        # Extract funding interval and next funding time from CCXT response
        funding_interval = item.get("fundingInterval", item.get("funding_interval", 480))
        if isinstance(funding_interval, (int, float)) and funding_interval > 0 and funding_interval <= 24:
            funding_interval = funding_interval * 60
        
        next_funding_ts = item.get("nextFundingTime") or item.get("next_funding_time")
        next_funding_time = None
        if next_funding_ts:
            try:
                if next_funding_ts > 1e12:
                    next_funding_time = datetime.fromtimestamp(next_funding_ts / 1000, tz=timezone.utc)
                else:
                    next_funding_time = datetime.fromtimestamp(next_funding_ts, tz=timezone.utc)
            except (ValueError, TypeError):
                pass
        
        return NormalizedFundingData(
            exchange_id=exchange_id,
            symbol=unified,
            funding_rate=rate,
            mark_price=mark,
            source=self.source_kind,
            funding_interval_minutes=int(funding_interval),
            next_funding_time=next_funding_time,
        )


class DefaultRESTFetcher(BaseFetcher):
    """REST fetcher using CCXT public endpoints (no authentication required)."""

    def __init__(self, market_type: str = "futures") -> None:
        self._market_type = market_type

    @property
    def source_kind(self) -> DataSourceKind:
        return DataSourceKind.REST

    async def fetch(
        self,
        exchange_id: str,
        symbols: list[str],
    ) -> list[NormalizedFundingData]:
        """Fetch funding rates using public API endpoints."""
        import ccxt.async_support as ccxt_async

        exchange_class = getattr(ccxt_async, exchange_id, None)
        if exchange_class is None:
            raise DataSourceError(f"ccxt has no class for {exchange_id}")

        config = {
            "enableRateLimit": True,
            "options": self._get_exchange_options(exchange_id),
        }
        exchange: Any = exchange_class(config)
        try:
            await exchange.load_markets()
            if not exchange.has.get("fetchFundingRates", False):
                raise DataSourceError(f"fetchFundingRates not supported by {exchange_id}")

            # Convert symbols to exchange-specific format
            exchange_symbols = [self._to_exchange_symbol(exchange_id, exchange, sym) for sym in symbols]
            
            logger.info(f"fetching_public_funding_rates", extra={"exchange": exchange_id, "symbols": exchange_symbols})
            payload = await exchange.fetch_funding_rates(exchange_symbols)
            items: list[dict[str, Any]]
            if isinstance(payload, dict):
                items = list(payload.values())
            elif isinstance(payload, list):
                items = payload
            else:
                raise DataSourceError("unexpected fetchFundingRates payload")

            rows: list[NormalizedFundingData] = []
            for item in items:
                row = self._parse_item(exchange_id, item, exchange)
                if row is not None and row.symbol in symbols:
                    rows.append(row)
            
            if not rows:
                logger.warning(f"no_matching_symbols", extra={"exchange": exchange_id, "requested": symbols})
                raise DataSourceError("Public REST batch returned no matching symbols")
            
            logger.info(f"fetch_complete", extra={"exchange": exchange_id, "fetched": len(rows)})
            return rows
        except Exception as exc:
            logger.error(f"Public API fetch failed for {exchange_id}: {exc}")
            raise DataSourceError(f"Public API fetch failed: {exc}")
        finally:
            await exchange.close()

    def _get_exchange_options(self, exchange_id: str) -> dict:
        """Get exchange-specific CCXT options for futures."""
        options = {
            "defaultType": "swap" if self._market_type == "futures" else self._market_type,
        }
        
        if exchange_id == "binance":
            options["defaultType"] = "future"
        elif exchange_id == "bybit":
            options["defaultType"] = "swap"
        elif exchange_id == "okx":
            options["defaultType"] = "swap"
        elif exchange_id == "bitget":
            options["defaultType"] = "swap"
        
        return options

    def _to_exchange_symbol(self, exchange_id: str, exchange: Any, symbol: str) -> str:
        """Convert standard BTC/USDT format to exchange-specific symbol."""
        try:
            market = exchange.market(symbol)
            return market["id"]
        except Exception:
            if exchange_id == "bybit":
                return symbol.replace("/", "")
            elif exchange_id == "okx":
                base = symbol.split("/")[0]
                return f"{base}-USDT-SWAP"
            elif exchange_id == "bitget":
                return symbol.replace("/", "")
            return symbol

    def _parse_item(
        self,
        exchange_id: str,
        item: dict[str, Any],
        exchange: Any,
    ) -> NormalizedFundingData | None:
        raw_symbol = str(item.get("symbol") or item.get("pair") or "")
        if not raw_symbol:
            return None
        try:
            market = exchange.market(raw_symbol)
            unified = str(market.get("symbol") or raw_symbol)
        except (KeyError, TypeError):
            if ":" in raw_symbol:
                unified = raw_symbol.split(":")[0].replace("-", "/") + "/USDT"
            elif "-" in raw_symbol and "USDT" in raw_symbol:
                base = raw_symbol.split("-")[0]
                unified = f"{base}/USDT"
            else:
                unified = raw_symbol.replace("USDT", "/USDT").replace("-SWAP", "")
        
        rate = float(item.get("fundingRate") or item.get("funding_rate") or 0.0)
        mark = float(item.get("markPrice") or item.get("mark_price") or item.get("indexPrice") or 0.0)
        if mark <= 0:
            return None
        
        funding_interval = item.get("fundingInterval", item.get("funding_interval", 480))
        if isinstance(funding_interval, (int, float)) and funding_interval > 0 and funding_interval <= 24:
            funding_interval = funding_interval * 60
        
        next_funding_ts = item.get("nextFundingTime") or item.get("next_funding_time")
        next_funding_time = None
        if next_funding_ts:
            try:
                if next_funding_ts > 1e12:
                    next_funding_time = datetime.fromtimestamp(next_funding_ts / 1000, tz=timezone.utc)
                else:
                    next_funding_time = datetime.fromtimestamp(next_funding_ts, tz=timezone.utc)
            except (ValueError, TypeError):
                pass
        
        return NormalizedFundingData(
            exchange_id=exchange_id,
            symbol=unified,
            funding_rate=rate,
            mark_price=mark,
            source=self.source_kind,
            funding_interval_minutes=int(funding_interval),
            next_funding_time=next_funding_time,
        )


class DefaultWSFetcher(BaseFetcher):
    """WebSocket fetcher using per-symbol single fetches."""
    def __init__(
        self,
        concurrency: int = 10,
        timeout: float = 5.0,
        retries: int = 2,
        backoff_base: float = 0.5,
        dynamic: bool = True,
        max_concurrency: int | None = None,
        scale_up_threshold: float = 0.05,
        scale_down_idle: float = 5.0,
    ) -> None:
        self._concurrency = int(concurrency)
        self._timeout = float(timeout)
        self._retries = int(retries)
        self._backoff_base = float(backoff_base)
        self._dynamic = bool(dynamic)
        self._max_concurrency = int(max_concurrency) if max_concurrency is not None else (self._concurrency * 2)
        self._scale_up_threshold = float(scale_up_threshold)
        self._scale_down_idle = float(scale_down_idle)

    @property
    def source_kind(self) -> DataSourceKind:
        return DataSourceKind.WEBSOCKET

    async def fetch(
        self,
        exchange_id: str,
        symbols: list[str],
    ) -> list[NormalizedFundingData]:
        """Fetch each symbol individually via WebSocket with configurable concurrency,
        per-symbol timeout and retry/backoff.
        """
        from src.data.ws_fetcher import fetch_via_websocket

        # choose semaphore implementation: dynamic or fixed
        if self._dynamic:
            sem = DynamicSemaphore(self._concurrency, exchange_id)
        else:
            sem = asyncio.Semaphore(self._concurrency)

        async def one(sym: str) -> NormalizedFundingData | None:
            attempt = 0
            while attempt <= self._retries:
                attempt += 1
                # measure wait time for acquiring slot to decide scaling
                t0 = time.monotonic()
                await sem.acquire()
                waited = time.monotonic() - t0
                try:
                    # scale-up if waits are high
                    if (
                        self._dynamic
                        and waited >= self._scale_up_threshold
                        and self._max_concurrency is not None
                        and getattr(sem, "limit", self._concurrency) < self._max_concurrency
                    ):
                        new_limit = min(getattr(sem, "limit", self._concurrency) * 2, self._max_concurrency)
                        # DynamicSemaphore.set_limit is async
                        if inspect.iscoroutinefunction(sem.set_limit):
                            await sem.set_limit(new_limit)
                        else:
                            sem.set_limit(new_limit)

                    coro = fetch_via_websocket(exchange_id, sym)
                    rows = await asyncio.wait_for(coro, timeout=self._timeout)
                    return rows[0] if rows else None
                except asyncio.TimeoutError:
                    logger.warning(
                        "ws_timeout",
                        extra={"exchange": exchange_id, "symbol": sym, "attempt": attempt},
                    )
                except (DataSourceError, OSError, TimeoutError) as exc:
                    logger.warning(
                        "ws_error",
                        extra={
                            "exchange": exchange_id,
                            "symbol": sym,
                            "attempt": attempt,
                            "error": str(exc),
                        },
                    )
                finally:
                    # release may be async for DynamicSemaphore
                    if inspect.iscoroutinefunction(getattr(sem, "release")):
                        await sem.release()
                    else:
                        sem.release()
                # backoff before next attempt
                await asyncio.sleep(self._backoff_base * (2 ** (attempt - 1)))
            return None

        # if dynamic, run a background monitor to scale-down after idle
        monitor_task = None
        if self._dynamic:
            monitor_task = asyncio.create_task(
                self._autoscale_monitor(sem, self._concurrency, self._scale_down_idle)
            )

        results = await asyncio.gather(*(one(sym) for sym in symbols))

        if monitor_task:
            monitor_task.cancel()
        rows = [r for r in results if r is not None]
        if not rows:
            raise DataSourceError(f"WebSocket fetch returned no data for {exchange_id}")
        return rows

    async def _autoscale_monitor(self, sem: "DynamicSemaphore | asyncio.Semaphore", initial: int, idle: float) -> None:
        # reduce dynamic semaphore back to initial after idle period
        try:
            idle_start = None
            while True:
                await asyncio.sleep(1.0)
                # only DynamicSemaphore supports attributes used here
                if not isinstance(sem, DynamicSemaphore):
                    return
                if sem.current == 0 and sem.limit > initial:
                    if idle_start is None:
                        idle_start = time.monotonic()
                    elif time.monotonic() - idle_start >= idle:
                        old_limit = sem.limit
                        await sem.set_limit(initial)
                        logger.info(
                            "scale_down_idle",
                            extra={
                                "exchange": sem._exchange_id,
                                "from": old_limit,
                                "to": initial,
                            },
                        )
                        idle_start = None
                else:
                    idle_start = None
        except asyncio.CancelledError:
            return

    async def log_diagnostics(self, exchange_id: str) -> dict:
        """Log and return diagnostic metrics for this fetcher's exchange."""
        from src.utils.metrics import get_metrics
        
        metrics = get_metrics()
        peak = await metrics.get_peak_concurrency(exchange_id)
        scale_events = await metrics.get_scale_events(exchange_id, last_n=10)
        snapshots = await metrics.get_concurrency_snapshots(exchange_id, last_n=5)

        diag = {
            "exchange_id": exchange_id,
            "peak_concurrency": peak,
            "scale_events_count": len(await metrics.get_scale_events(exchange_id)),
            "recent_scale_events": [
                {
                    "timestamp": e.timestamp,
                    "direction": e.direction,
                    "from": e.from_value,
                    "to": e.to_value,
                }
                for e in scale_events
            ],
            "recent_snapshots": [
                {
                    "timestamp": s.timestamp,
                    "current": s.current,
                    "limit": s.limit,
                }
                for s in snapshots
            ],
        }

        logger.info(
            "diagnostics",
            extra={
                "exchange": exchange_id,
                "peak_concurrency": peak,
                "scale_events_count": diag["scale_events_count"],
            },
        )
        return diag

    def get_diagnostics_summary(self, exchange_id: str) -> str:
        """Return a human-readable diagnostics summary string."""
        import asyncio

        loop = None
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            pass
        
        if loop and loop.is_running():
            # Can't run async in running loop, return placeholder
            return f"[async] Diagnostics for {exchange_id} - check UI or logs"
        
        # No running loop, safe to run sync
        try:
            from src.utils.metrics import get_metrics
            metrics = get_metrics()
            peak = asyncio.run(metrics.get_peak_concurrency(exchange_id))
            scale_events = asyncio.run(metrics.get_scale_events(exchange_id, last_n=5))
            
            lines = [
                f"Diagnostics for {exchange_id}:",
                f"  Peak Concurrency: {peak}",
                f"  Total Scale Events: {len(scale_events)}",
            ]
            if scale_events:
                lines.append("  Recent Scale Events:")
                for e in scale_events[:3]:
                    direction_str = "↑" if e.direction == "up" else "↓"
                    lines.append(f"    {direction_str} {e.from_value} → {e.to_value} ({time.strftime('%H:%M:%S', time.localtime(e.timestamp))})")
            return "\n".join(lines)
        except Exception as exc:
            return f"Diagnostics for {exchange_id}: error - {exc}"


class DynamicSemaphore:
    """A semaphore whose limit can be changed at runtime.

    Methods are async to coordinate with asyncio.Condition.
    """

    def __init__(self, limit: int, exchange_id: str | None = None) -> None:
        self._limit = int(limit)
        self._current = 0
        self._cond = asyncio.Condition()
        self._exchange_id = exchange_id
        self._metrics = None  # Lazy load

    @property
    def _metrics_collector(self):
        """Lazy load metrics collector to avoid circular imports."""
        if self._metrics is None:
            from src.utils.metrics import get_metrics
            self._metrics = get_metrics()
        return self._metrics

    @property
    def limit(self) -> int:
        return self._limit

    @property
    def current(self) -> int:
        return self._current

    async def acquire(self) -> None:
        async with self._cond:
            while self._current >= self._limit:
                await self._cond.wait()
            self._current += 1
            # Record concurrency snapshot on acquire
            if self._exchange_id:
                metrics = self._metrics_collector
                await metrics.record_concurrency_snapshot(
                    self._exchange_id, self._current, self._limit
                )

    async def release(self) -> None:
        async with self._cond:
            if self._current > 0:
                self._current -= 1
            self._cond.notify_all()

    async def set_limit(self, new_limit: int) -> None:
        async with self._cond:
            old_limit = self._limit
            self._limit = int(new_limit)
            self._cond.notify_all()
            # Record scale event
            if self._exchange_id:
                metrics = self._metrics_collector
                direction = "up" if new_limit > old_limit else "down"
                await metrics.record_scale_event(
                    self._exchange_id, direction, old_limit, new_limit
                )
                logger.info(
                    "scale_event",
                    extra={
                        "exchange": self._exchange_id,
                        "direction": direction,
                        "from": old_limit,
                        "to": new_limit,
                    },
                )

    # convenience for compatibility with `asyncio.Semaphore` context manager
    def __enter__(self):
        raise RuntimeError("Use 'await sem.acquire()' with DynamicSemaphore")

    def __exit__(self, exc_type, exc, tb):
        return False


class CustomFetcher(BaseFetcher):
    """Wrapper for custom fetch functions (used in tests)."""

    def __init__(
        self,
        fetch_fn: callable,
        kind: DataSourceKind = DataSourceKind.REST,
        is_per_symbol: bool = True,
    ) -> None:
        self._fetch_fn = fetch_fn
        self._kind = kind
        self._per_symbol = is_per_symbol

    @property
    def source_kind(self) -> DataSourceKind:
        return self._kind

    async def fetch(
        self,
        exchange_id: str,
        symbols: list[str],
    ) -> list[NormalizedFundingData]:
        """Delegate to custom fetch function, adapting between interfaces."""
        if self._per_symbol:
            rows = []
            for sym in symbols:
                try:
                    result = await self._fetch_fn(exchange_id, sym)
                    if isinstance(result, list):
                        rows.extend(result)
                    else:
                        rows.append(result)
                except (DataSourceError, Exception):
                    pass
            if not rows:
                raise DataSourceError(f"Custom fetcher returned no data for {exchange_id}")
            return rows
        else:
            return await self._fetch_fn(exchange_id, symbols)
