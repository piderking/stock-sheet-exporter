"""Ticker symbol normalization, deduplication, and validation."""

import re

_SPLIT_RE = re.compile(r"[\s,;]+")
_VALID_SYMBOL_RE = re.compile(r"^[A-Z0-9^][A-Z0-9.\-^=]{0,14}$")


def parse_symbols(
    symbols: list[str] | None = None,
    symbols_text: str | None = None,
    max_symbols: int = 100,
) -> tuple[list[str], list[str]]:
    """Parse raw symbol lists/text into (valid_symbols, invalid_symbols).

    Normalizes tokens (uppercase, strips leading '$'), deduplicates in insertion
    order, and enforces max_symbols on valid symbols.
    """
    raw_items: list[str] = []
    if symbols:
        raw_items.extend(symbols)
    if symbols_text:
        raw_items.append(symbols_text)

    valid: list[str] = []
    invalid: list[str] = []
    seen_valid: set[str] = set()
    seen_invalid: set[str] = set()

    for item in raw_items:
        for token in _SPLIT_RE.split(item.strip()):
            cleaned = token.strip().lstrip("$").upper()
            if not cleaned:
                continue
            if _VALID_SYMBOL_RE.match(cleaned):
                if cleaned not in seen_valid:
                    seen_valid.add(cleaned)
                    valid.append(cleaned)
            else:
                if cleaned not in seen_invalid:
                    seen_invalid.add(cleaned)
                    invalid.append(cleaned)

    if len(valid) > max_symbols:
        raise ValueError(f"Too many symbols ({len(valid)} provided, max {max_symbols}).")

    return valid, invalid
