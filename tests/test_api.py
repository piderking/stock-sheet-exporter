"""API and service tests for the Stock Sheet Exporter."""

import asyncio
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.providers.base import BaseDataProvider
from app.providers.mock_provider import MockDataProvider
from app.schema import COLUMN_DEFINITIONS, COLUMN_PRESETS
from app.services.fetcher import MarketDataService

client = TestClient(main_module.app)


@pytest.fixture(autouse=True)
def use_mock_market_service(monkeypatch: pytest.MonkeyPatch) -> Iterator[MarketDataService]:
    mock_service = MarketDataService(provider=MockDataProvider(), cache_ttl_seconds=300)
    monkeypatch.setattr(main_module, "market_service", mock_service)
    yield mock_service


def test_health_endpoint() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["provider"] == "mock"
    assert body["demo_mode"] is True
    assert body["version"]


def test_schema_endpoint_and_presets() -> None:
    response = client.get("/api/schema")
    assert response.status_code == 200
    body = response.json()
    assert body["demo_mode"] is True
    assert len(body["columns"]) == len(COLUMN_DEFINITIONS) == 102
    all_keys = {col["key"] for col in body["columns"]}
    assert len(all_keys) == len(COLUMN_DEFINITIONS)

    # First 17 columns remain Dad's Core default visible columns in exact order
    assert [col["key"] for col in body["columns"][:17]] == [
        "symbol",
        "company_name",
        "price",
        "div_yield_fwd",
        "eps_fy0",
        "eps_fy1",
        "eps_fy2",
        "rev_fy0",
        "rev_fy1",
        "rev_fy2",
        "roe_ttm",
        "inst_ownership_pct",
        "peg_ttm",
        "peg_fwd",
        "latest_qtr_eps",
        "latest_qtr_rev",
        "latest_qtr_period",
    ]
    assert len(body["presets"]) == len(COLUMN_PRESETS)
    assert body["presets"][0]["id"] == "dad-collection"
    assert body["presets"][0]["name"] == "Dad Collection"
    for preset in body["presets"]:
        assert preset["columns"], f"Preset {preset['id']} has no columns"
        for key in preset["columns"]:
            assert key in all_keys, f"Unknown key {key!r} in preset {preset['id']}"


def test_pages_and_running_docs_serve_html() -> None:
    home = client.get("/")
    assert home.status_code == 200
    assert "text/html" in home.headers["content-type"]
    assert home.headers.get("cache-control") == "no-cache"
    assert "Stock Sheet Exporter" in home.text
    assert "Copy for Excel" in home.text
    assert "columnSetButtons" in home.text
    assert "Dad Collection" in home.text
    assert "Dad's" not in home.text
    assert "/static/app.js?v=" in home.text

    static_js = client.get("/static/app.js")
    assert static_js.status_code == 200
    assert static_js.headers.get("cache-control") == "no-cache"

    guide = client.get("/guide")
    assert guide.status_code == 200
    assert "text/html" in guide.headers["content-type"]
    assert guide.headers.get("cache-control") == "no-cache"
    assert "Column Dictionary" in guide.text
    assert "Dad Collection" in guide.text
    assert "Dad's" not in guide.text

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "Swagger UI" in docs.text


def test_symbol_parsing_normalization_and_dedup() -> None:
    response = client.post(
        "/api/data",
        json={
            "symbols": ["$bidu", "MSFT"],
            "symbols_text": "msft, aapl\nBAD!SYM, bidu, brk.b",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert [row["symbol"] for row in body["rows"]] == ["BIDU", "MSFT", "AAPL", "BRK.B"]
    assert body["invalid_symbols"] == ["BAD!SYM"]
    assert all(row["ok"] is True for row in body["rows"])


def test_data_endpoint_returns_rows_and_column_filtering() -> None:
    response = client.post(
        "/api/data",
        json={
            "symbols": ["BIDU", "CUSTOMX"],
            "columns": ["symbol", "price", "eps_fy2", "rev_fy2", "peg_fwd", "pe_fwd", "rsi_14"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert [col["key"] for col in body["columns"]] == [
        "symbol",
        "price",
        "eps_fy2",
        "rev_fy2",
        "peg_fwd",
        "pe_fwd",
        "rsi_14",
    ]
    assert len(body["rows"]) == 2
    assert body["rows"][0]["values"] == {
        "symbol": "BIDU",
        "price": 63.49,
        "eps_fy2": 7.22,
        "rev_fy2": 22_260_000_000,
        "peg_fwd": None,
        "pe_fwd": 12.86,
        "rsi_14": 36.4,
    }
    assert body["rows"][1]["values"]["symbol"] == "CUSTOMX"
    assert isinstance(body["rows"][1]["values"]["price"], float)


def test_data_endpoint_rejects_empty_symbols() -> None:
    response = client.post("/api/data", json={"symbols": [], "symbols_text": "   , ; "})
    assert response.status_code == 400
    assert "valid stock symbol" in response.json()["detail"].lower()


def test_search_endpoint() -> None:
    by_name = client.get("/api/search", params={"q": "baidu", "limit": 5})
    assert by_name.status_code == 200
    body = by_name.json()
    assert body["query"] == "baidu"
    assert len(body["results"]) == 1
    assert body["results"][0]["symbol"] == "BIDU"
    assert body["results"][0]["name"] == "Baidu, Inc."

    by_prefix = client.get("/api/search", params={"q": "aa", "limit": 5})
    assert by_prefix.status_code == 200
    assert by_prefix.json()["results"][0]["symbol"] == "AAPL"


def test_export_tsv_with_headers_revenue_units_and_large_integer() -> None:
    raw_resp = client.post(
        "/api/export/tsv",
        json={
            "symbols": ["BIDU", "AAPL"],
            "columns": ["symbol", "price", "rev_fy0", "roe_ttm", "volume"],
            "include_headers": True,
            "revenue_unit": "raw",
        },
    )
    assert raw_resp.status_code == 200
    assert "text/tab-separated-values" in raw_resp.headers["content-type"]
    assert raw_resp.text.split("\r\n") == [
        "Symbol\tPrice\tRev Est (FY0)\tROE (TTM)\tVolume",
        "BIDU\t63.49\t19010000000\t2.94%\t2956625",
        "AAPL\t355.58\t528237000000\t142.26%\t22683910",
    ]

    billions_resp = client.post(
        "/api/export/tsv",
        json={
            "symbols": ["BIDU"],
            "columns": ["symbol", "rev_fy0", "volume", "peg_fwd"],
            "include_headers": False,
            "revenue_unit": "billions",
        },
    )
    assert billions_resp.status_code == 200
    # large_number scales to billions, large_integer (volume) stays exact integer (registry order: peg_fwd before volume)
    assert billions_resp.text == "BIDU\t19.01\t\t2956625"

    short_resp = client.post(
        "/api/export/tsv",
        json={
            "symbols": ["BIDU"],
            "columns": ["symbol", "rev_fy0", "latest_qtr_rev", "volume"],
            "include_headers": False,
            "revenue_unit": "short",
        },
    )
    assert short_resp.status_code == 200
    assert short_resp.text == "BIDU\t$19.01B\t$4.62B\t2956625"


def test_export_csv_endpoint() -> None:
    response = client.post(
        "/api/export/csv",
        json={
            "symbols": ["BIDU"],
            "columns": ["symbol", "company_name", "price", "rev_fy0"],
            "include_headers": True,
            "revenue_unit": "billions",
        },
    )
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert 'filename="stock-data.csv"' in response.headers["content-disposition"]
    lines = response.text.strip().split("\r\n")
    assert lines == [
        "Symbol,Company,Price,Rev Est (FY0)",
        'BIDU,"Baidu, Inc.",63.49,19.01',
    ]


def test_cache_and_force_refresh() -> None:
    class CountingProvider(BaseDataProvider):
        name = "counting"
        is_demo = False

        def __init__(self) -> None:
            self.calls = 0

        async def fetch_symbol(self, symbol: str) -> dict[str, object]:
            self.calls += 1
            return {
                "symbol": symbol,
                "company_name": f"Co {self.calls}",
                "price": float(100 + self.calls),
            }

    counting = CountingProvider()
    service = MarketDataService(provider=counting, cache_ttl_seconds=300)

    async def _run() -> tuple[object, object, object]:
        first = await service.fetch(["AAPL"], columns=["symbol", "price"])
        second = await service.fetch(["AAPL"], columns=["symbol", "price"])
        refreshed = await service.fetch(["AAPL"], columns=["symbol", "price"], force_refresh=True)
        return first, second, refreshed

    first, second, refreshed = asyncio.run(_run())

    assert counting.calls == 2
    assert first.rows[0].values["price"] == 101.0
    assert second.rows[0].values["price"] == 101.0
    assert refreshed.rows[0].values["price"] == 102.0
