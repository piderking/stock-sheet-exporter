"""FastAPI entrypoint for the Stock Sheet Exporter web app."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import get_settings
from app.schema import (
    COLUMN_DEFINITIONS,
    COLUMN_PRESETS,
    DataRequest,
    DataResponse,
    ExportRequest,
    HealthResponse,
    SchemaResponse,
    SearchResponse,
)
from app.services.export import rows_to_csv, rows_to_tsv
from app.services.fetcher import MarketDataService, get_provider
from app.services.symbols import parse_symbols

STATIC_DIR = Path(__file__).resolve().parent / "static"

settings = get_settings()
provider = get_provider(settings.data_provider, http_timeout=settings.http_timeout_seconds)
market_service = MarketDataService(
    provider=provider,
    cache_ttl_seconds=settings.cache_ttl_seconds,
    fetch_concurrency=settings.fetch_concurrency,
)

_API_DESCRIPTION = """
Fetch live equity & ETF fundamentals, multi-year analyst estimates, valuation ratios,
ownership stats, and technical indicators in spreadsheet-ready formats.

- **Web App:** `/`
- **Running User Guide & Column Dictionary:** `/guide`
- **Interactive API Docs (Swagger):** `/docs`
- **ReDoc Reference:** `/redoc`
"""

_OPENAPI_TAGS = [
    {"name": "System", "description": "Service health and active data provider metadata."},
    {"name": "Schema", "description": "Column definitions, formats, sources, and built-in presets."},
    {"name": "Market Data", "description": "Fetch live stock rows and export Excel-ready TSV or CSV."},
]

app = FastAPI(
    title=settings.app_title,
    version=__version__,
    description=_API_DESCRIPTION,
    openapi_tags=_OPENAPI_TAGS,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def add_static_cache_headers(request: Request, call_next) -> Response:
    """Ensure HTML and static JS/CSS revalidate on every page load after redeploys."""
    response = await call_next(request)
    path = request.url.path
    if path in ("/", "/guide") or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def _parse_or_400(payload: DataRequest) -> tuple[list[str], list[str]]:
    try:
        valid, invalid = parse_symbols(
            symbols=payload.symbols,
            symbols_text=payload.symbols_text,
            max_symbols=settings.max_symbols_per_request,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not valid:
        raise HTTPException(
            status_code=400,
            detail="Please enter at least one valid stock symbol.",
        )
    return valid, invalid


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    """Serve the single-page frontend."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/guide", include_in_schema=False)
async def guide() -> FileResponse:
    """Serve the in-app running documentation and searchable column dictionary."""
    return FileResponse(STATIC_DIR / "guide.html")


@app.get(
    "/api/health",
    response_model=HealthResponse,
    tags=["System"],
    summary="Health check",
    description="Returns service health status, active data provider (`live` or `mock`), and version.",
)
async def health() -> HealthResponse:
    """Return service health and active provider metadata."""
    return HealthResponse(
        status="ok",
        provider=market_service.provider.name,
        demo_mode=market_service.provider.is_demo,
        version=__version__,
    )


@app.get(
    "/api/schema",
    response_model=SchemaResponse,
    tags=["Schema"],
    summary="List all columns and presets",
    description="Returns every supported column specification along with built-in column set presets.",
)
async def schema() -> SchemaResponse:
    """Return the available spreadsheet columns and built-in column presets."""
    return SchemaResponse(
        demo_mode=market_service.provider.is_demo,
        provider=market_service.provider.name,
        columns=COLUMN_DEFINITIONS,
        presets=COLUMN_PRESETS,
    )


@app.get(
    "/api/search",
    response_model=SearchResponse,
    tags=["Market Data"],
    summary="Autocomplete stock and ETF symbols",
    description="Search ticker symbols and company names for instant picker autocomplete.",
)
async def search_symbols(
    q: str = Query(..., min_length=1, max_length=60, description="Ticker or company name query"),
    limit: int = Query(8, ge=1, le=20, description="Maximum number of suggestions"),
) -> SearchResponse:
    """Return autocomplete ticker/company suggestions."""
    return await market_service.search_symbols(q, limit=limit)


@app.post(
    "/api/data",
    response_model=DataResponse,
    tags=["Market Data"],
    summary="Fetch stock rows",
    description="Fetch raw typed values for one or more ticker symbols, projected to optional columns.",
)
async def fetch_data(payload: DataRequest) -> DataResponse:
    """Fetch formatted stock metrics for the requested symbols."""
    valid, invalid = _parse_or_400(payload)
    return await market_service.fetch(
        symbols=valid,
        columns=payload.columns,
        force_refresh=payload.force_refresh,
        invalid_symbols=invalid,
    )


@app.post(
    "/api/export/tsv",
    response_class=PlainTextResponse,
    tags=["Market Data"],
    summary="Export Excel-ready TSV",
    description="Returns tab-separated values with CRLF line endings ready to paste into Excel.",
)
async def export_tsv(payload: ExportRequest) -> PlainTextResponse:
    """Return Excel-ready tab-separated values for the requested symbols."""
    valid, invalid = _parse_or_400(payload)
    data = await market_service.fetch(
        symbols=valid,
        columns=payload.columns,
        force_refresh=payload.force_refresh,
        invalid_symbols=invalid,
    )
    tsv_text = rows_to_tsv(
        columns=data.columns,
        rows=data.rows,
        include_headers=payload.include_headers,
        revenue_unit=payload.revenue_unit,
    )
    return PlainTextResponse(
        content=tsv_text,
        media_type="text/tab-separated-values; charset=utf-8",
    )


@app.post(
    "/api/export/csv",
    tags=["Market Data"],
    summary="Export downloadable CSV",
    description="Returns an RFC 4180 CSV attachment (`stock-data.csv`) for the requested symbols and columns.",
)
async def export_csv(payload: ExportRequest) -> Response:
    """Return a downloadable CSV file for the requested symbols."""
    valid, invalid = _parse_or_400(payload)
    data = await market_service.fetch(
        symbols=valid,
        columns=payload.columns,
        force_refresh=payload.force_refresh,
        invalid_symbols=invalid,
    )
    csv_text = rows_to_csv(
        columns=data.columns,
        rows=data.rows,
        include_headers=payload.include_headers,
        revenue_unit=payload.revenue_unit,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="stock-data.csv"'},
    )
