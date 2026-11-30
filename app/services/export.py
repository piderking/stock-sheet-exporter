"""Excel-ready TSV and CSV export formatting."""

import csv
import io
import re
from typing import Any

from app.schema import ColumnFormat, ColumnSpec, RevenueUnit, SymbolRow

_WHITESPACE_RE = re.compile(r"[\t\r\n]+")


def _format_short_currency(num: float) -> str:
    abs_num = abs(num)
    sign = "-" if num < 0 else ""
    if abs_num >= 1e12:
        return f"{sign}${abs_num / 1e12:.2f}T"
    if abs_num >= 1e9:
        return f"{sign}${abs_num / 1e9:.2f}B"
    if abs_num >= 1e6:
        return f"{sign}${abs_num / 1e6:.2f}M"
    return f"{sign}${int(round(abs_num))}"


def format_excel_value(
    value: Any,
    fmt: ColumnFormat,
    revenue_unit: RevenueUnit = "raw",
) -> str:
    """Format a cell value cleanly for Excel copy-paste and CSV export."""
    if value is None:
        return ""

    if fmt == "percent":
        return f"{float(value) * 100:.2f}%"
    if fmt in ("currency", "number"):
        return f"{float(value):.2f}"
    if fmt in ("integer", "large_integer"):
        return f"{int(round(float(value)))}"
    if fmt == "large_number":
        num = float(value)
        if revenue_unit == "billions":
            return f"{num / 1e9:.2f}"
        if revenue_unit == "short":
            return _format_short_currency(num)
        return f"{int(round(num))}"

    return _WHITESPACE_RE.sub(" ", str(value)).strip()


def _build_matrix(
    columns: list[ColumnSpec],
    rows: list[SymbolRow],
    include_headers: bool,
    revenue_unit: RevenueUnit = "raw",
) -> list[list[str]]:
    matrix: list[list[str]] = []
    if include_headers:
        matrix.append([col.label for col in columns])

    for row in rows:
        formatted_row = [
            format_excel_value(row.values.get(col.key), col.format, revenue_unit=revenue_unit)
            for col in columns
        ]
        matrix.append(formatted_row)

    return matrix


def rows_to_tsv(
    columns: list[ColumnSpec],
    rows: list[SymbolRow],
    include_headers: bool = True,
    revenue_unit: RevenueUnit = "raw",
) -> str:
    """Serialize rows into Windows/Excel-friendly tab-separated text (CRLF)."""
    matrix = _build_matrix(columns, rows, include_headers, revenue_unit=revenue_unit)
    return "\r\n".join("\t".join(cells) for cells in matrix)


def rows_to_csv(
    columns: list[ColumnSpec],
    rows: list[SymbolRow],
    include_headers: bool = True,
    revenue_unit: RevenueUnit = "raw",
) -> str:
    """Serialize rows into standard RFC 4180 CSV text."""
    matrix = _build_matrix(columns, rows, include_headers, revenue_unit=revenue_unit)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerows(matrix)
    return buffer.getvalue()
