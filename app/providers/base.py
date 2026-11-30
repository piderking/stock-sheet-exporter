"""Abstract base class for market data providers."""

import asyncio
from abc import ABC, abstractmethod
from typing import Any


class BaseDataProvider(ABC):
    """Interface that all market data providers must implement."""

    name: str = "base"
    is_demo: bool = False

    @abstractmethod
    async def fetch_symbol(self, symbol: str) -> dict[str, Any]:
        """Fetch raw metric values keyed by ColumnSpec.key for a single symbol."""

    async def fetch_batch(
        self,
        symbols: list[str],
        concurrency: int = 8,
    ) -> dict[str, dict[str, Any] | Exception]:
        """Fetch multiple symbols concurrently with bounded concurrency."""
        semaphore = asyncio.Semaphore(max(1, concurrency))

        async def _fetch_one(sym: str) -> tuple[str, dict[str, Any] | Exception]:
            async with semaphore:
                try:
                    return sym, await self.fetch_symbol(sym)
                except Exception as exc:  # pragma: no cover - defensive per-symbol boundary
                    return sym, exc

        results = await asyncio.gather(*(_fetch_one(sym) for sym in symbols))
        return dict(results)

    async def search_symbols(self, query: str, limit: int = 8) -> list[dict[str, str]]:
        """Search stock/ETF symbols by ticker or company name."""
        return []
