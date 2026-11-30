"""Market data fetching service with per-symbol TTL caching."""

import time
from datetime import datetime, timezone
from typing import Any

from app.providers.base import BaseDataProvider
from app.providers.live_provider import LiveMarketDataProvider
from app.providers.mock_provider import MockDataProvider
from app.schema import DataResponse, SearchResponse, SymbolRow, SymbolSuggestion, get_columns


def get_provider(name: str, http_timeout: float = 15.0) -> BaseDataProvider:
    """Resolve a provider instance by configured name."""
    normalized = name.strip().lower()
    if normalized == "live":
        return LiveMarketDataProvider(timeout=http_timeout)
    if normalized == "mock":
        return MockDataProvider()
    raise ValueError(f"Unsupported data provider: {name!r}")


class MarketDataService:
    """Coordinates provider lookups, TTL caching, and column projection."""

    def __init__(
        self,
        provider: BaseDataProvider,
        cache_ttl_seconds: int = 300,
        fetch_concurrency: int = 8,
    ) -> None:
        self.provider = provider
        self.cache_ttl_seconds = max(0, cache_ttl_seconds)
        self.fetch_concurrency = max(1, fetch_concurrency)
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def clear_cache(self) -> None:
        """Clear all cached symbol payloads."""
        self._cache.clear()

    def _get_cached(self, symbol: str, now: float) -> dict[str, Any] | None:
        entry = self._cache.get(symbol)
        if entry is None:
            return None
        expires_at, payload = entry
        if now >= expires_at:
            self._cache.pop(symbol, None)
            return None
        return payload

    async def fetch(
        self,
        symbols: list[str],
        columns: list[str] | None = None,
        force_refresh: bool = False,
        invalid_symbols: list[str] | None = None,
    ) -> DataResponse:
        """Fetch rows for symbols and project them to the requested columns."""
        selected_columns = get_columns(columns)
        selected_keys = [col.key for col in selected_columns]
        now = time.monotonic()

        cached_results: dict[str, dict[str, Any]] = {}
        missing_symbols: list[str] = []

        for sym in symbols:
            if not force_refresh:
                cached = self._get_cached(sym, now)
                if cached is not None:
                    cached_results[sym] = cached
                    continue
            missing_symbols.append(sym)

        fetched_results: dict[str, dict[str, Any] | Exception] = {}
        if missing_symbols:
            fetched_results = await self.provider.fetch_batch(
                missing_symbols,
                concurrency=self.fetch_concurrency,
            )
            expires_at = time.monotonic() + self.cache_ttl_seconds
            for sym, result in fetched_results.items():
                if not isinstance(result, Exception) and self.cache_ttl_seconds > 0:
                    self._cache[sym] = (expires_at, result)

        rows: list[SymbolRow] = []
        for sym in symbols:
            raw_or_exc = cached_results.get(sym)
            if raw_or_exc is None:
                raw_or_exc = fetched_results.get(sym)

            if isinstance(raw_or_exc, Exception):
                rows.append(
                    SymbolRow(
                        symbol=sym,
                        ok=False,
                        error=str(raw_or_exc),
                        values={"symbol": sym} if "symbol" in selected_keys else {},
                    )
                )
            elif raw_or_exc is None:
                rows.append(
                    SymbolRow(
                        symbol=sym,
                        ok=False,
                        error="No data returned",
                        values={"symbol": sym} if "symbol" in selected_keys else {},
                    )
                )
            else:
                projected = {key: raw_or_exc.get(key) for key in selected_keys}
                rows.append(SymbolRow(symbol=sym, ok=True, values=projected))

        return DataResponse(
            demo_mode=self.provider.is_demo,
            provider=self.provider.name,
            fetched_at=datetime.now(timezone.utc).isoformat(),
            columns=selected_columns,
            rows=rows,
            invalid_symbols=invalid_symbols or [],
        )

    async def search_symbols(self, query: str, limit: int = 8) -> SearchResponse:
        """Search stock/ETF suggestions via the active data provider."""
        raw_items = await self.provider.search_symbols(query, limit=limit)
        suggestions = [SymbolSuggestion(**item) for item in raw_items]
        return SearchResponse(query=query.strip(), results=suggestions)
