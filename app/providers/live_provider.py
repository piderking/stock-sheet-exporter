"""Live multi-source market data provider (StockAnalysis, Yahoo, TradingView, WallStreetZen)."""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

import httpx

from app.providers.base import BaseDataProvider

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
}

_YAHOO_EXCHANGE_MAP = {
    "NMS": "NASDAQ",
    "NGM": "NASDAQ",
    "NCM": "NASDAQ",
    "NAS": "NASDAQ",
    "NYQ": "NYSE",
    "NYS": "NYSE",
    "ASE": "AMEX",
    "PCX": "NYSEARCA",
    "BTS": "BATS",
}

_WSZ_EXCHANGE_SLUGS = {
    "NASDAQ": "nasdaq",
    "NYSE": "nyse",
    "AMEX": "amex",
    "NYSEARCA": "nysearca",
}

_TV_COLUMNS = [
    "name",
    "sector",
    "industry",
    "close",
    "change",
    "market_cap_basic",
    "enterprise_value_fq",
    "price_earnings_ttm",
    "price_book_fq",
    "price_sales_current",
    "enterprise_value_ebitda_ttm",
    "price_earnings_growth_ttm",
    "price_free_cash_flow_ttm",
    "gross_margin",
    "operating_margin",
    "after_tax_margin",
    "return_on_equity",
    "return_on_assets",
    "debt_to_equity",
    "current_ratio",
    "quick_ratio",
    "free_cash_flow_ttm",
    "dividends_yield_current",
    "dividend_payout_ratio_ttm",
    "price_52_week_high",
    "price_52_week_low",
    "beta_1_year",
    "volume",
    "average_volume_30d_calc",
    "Perf.W",
    "Perf.1M",
    "Perf.3M",
    "Perf.6M",
    "Perf.YTD",
    "Perf.Y",
    "RSI",
    "SMA50",
    "SMA200",
    "Recommend.All",
    "earnings_per_share_fq",
    "total_revenue_fq",
]

_COMPACT_NUM_RE = re.compile(r"^(-?\d+(?:\.\d+)?)\s*([KMBT])?$", re.IGNORECASE)
_UNIT_MULTIPLIERS = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
_JSON_DECODER = json.JSONDecoder()


def _first_not_none(*values: Any) -> Any:
    for val in values:
        if val is not None:
            return val
    return None


def decode_sveltekit_data(data_arr: list[Any]) -> Any:
    """Resolve SvelteKit devalue index-encoded payload arrays into Python objects."""
    if not data_arr:
        return {}
    memo: dict[int, Any] = {}
    length = len(data_arr)

    def _resolve(idx: Any) -> Any:
        if isinstance(idx, bool) or not isinstance(idx, int):
            return idx
        if idx < 0 or idx >= length:
            return None
        if idx in memo:
            return memo[idx]
        raw = data_arr[idx]
        if isinstance(raw, list):
            out: list[Any] = []
            memo[idx] = out
            for item in raw:
                out.append(_resolve(item))
            return out
        if isinstance(raw, dict):
            out_dict: dict[str, Any] = {}
            memo[idx] = out_dict
            for key, val in raw.items():
                out_dict[key] = _resolve(val)
            return out_dict
        return raw

    return _resolve(0)


def parse_percent_str(raw: str | None) -> float | None:
    """Parse percentage text like '2.94%' into decimal ratio 0.0294."""
    if raw is None:
        return None
    cleaned = str(raw).strip()
    if not cleaned or cleaned.lower() in {"n/a", "na", "nm", "-", "--"}:
        return None
    cleaned = cleaned.rstrip("%").replace(",", "").lstrip("+").strip()
    try:
        return float(cleaned) / 100.0
    except ValueError:
        return None


def parse_float_str(raw: str | None) -> float | None:
    """Parse numeric text like '4.39' into float, returning None for n/a or NM."""
    if raw is None:
        return None
    cleaned = str(raw).strip()
    if not cleaned or cleaned.lower() in {"n/a", "na", "nm", "-", "--"}:
        return None
    cleaned = cleaned.replace(",", "").replace("$", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_compact_number_str(raw: str | None) -> float | None:
    """Parse exact integers or compact suffixes like '$5.21T', '143.47M', '-9.04B'."""
    if raw is None:
        return None
    cleaned = str(raw).strip()
    if not cleaned or cleaned.lower() in {"n/a", "na", "nm", "-", "--"}:
        return None
    cleaned = cleaned.replace(",", "").replace("$", "").lstrip("+").strip()
    match = _COMPACT_NUM_RE.match(cleaned)
    if not match:
        return None
    num = float(match.group(1))
    suffix = match.group(2)
    if suffix:
        num *= _UNIT_MULTIPLIERS[suffix.upper()]
    return num


def map_tv_recommend(score: float | None) -> str | None:
    """Convert TradingView numeric Recommend.All [-1, 1] into a readable signal."""
    if score is None:
        return None
    val = float(score)
    if val >= 0.5:
        return "Strong Buy"
    if val >= 0.1:
        return "Buy"
    if val > -0.1:
        return "Neutral"
    if val > -0.5:
        return "Sell"
    return "Strong Sell"


def _sa_items_map(section: dict[str, Any] | None) -> dict[str, tuple[str, str]]:
    """Map StockAnalysis section items to (value, hover) strings."""
    if not isinstance(section, dict):
        return {}
    items = section.get("data")
    if not isinstance(items, list):
        return {}
    result: dict[str, tuple[str, str]] = {}
    for item in items:
        if isinstance(item, dict) and "id" in item:
            val = str(item.get("value") or "")
            hover = str(item.get("hover") or "")
            result[str(item["id"])] = (val, hover)
    return result


def _sa_pick_text(items: dict[str, tuple[str, str]], key: str) -> str | None:
    pair = items.get(key)
    if not pair:
        return None
    val = pair[0].strip()
    if not val or val.lower() in {"n/a", "na", "nm", "-", "--"}:
        return None
    return val


def _sa_pick_num(items: dict[str, tuple[str, str]], key: str) -> float | None:
    pair = items.get(key)
    if not pair:
        return None
    val, hover = pair
    return _first_not_none(parse_compact_number_str(hover), parse_compact_number_str(val))


def _sa_pick_float(items: dict[str, tuple[str, str]], key: str) -> float | None:
    pair = items.get(key)
    if not pair:
        return None
    val, hover = pair
    return _first_not_none(parse_float_str(hover), parse_float_str(val))


def _sa_pick_pct(items: dict[str, tuple[str, str]], key: str) -> float | None:
    pair = items.get(key)
    if not pair:
        return None
    val, hover = pair
    return _first_not_none(parse_percent_str(hover), parse_percent_str(val))


def parse_stockanalysis_statistics(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract all quote, fundamental, ownership, and score fields from StockAnalysis."""
    nodes = payload.get("nodes")
    if not isinstance(nodes, list):
        return {}

    out: dict[str, Any] = {}
    if len(nodes) > 1 and isinstance(nodes[1], dict) and nodes[1].get("data"):
        node1 = decode_sveltekit_data(nodes[1]["data"])
        info = node1.get("info") if isinstance(node1, dict) else None
        if isinstance(info, dict):
            quote = info.get("quote") if isinstance(info.get("quote"), dict) else {}
            name = info.get("nameFull") or info.get("name")
            if name:
                out["company_name"] = str(name)
            if info.get("exchange"):
                out["exchange"] = str(info["exchange"]).upper()
            if info.get("type"):
                out["asset_type"] = str(info["type"]).lower()

            if isinstance(quote.get("p"), (int, float)):
                out["price"] = float(quote["p"])
            if isinstance(quote.get("cp"), (int, float)):
                out["change_pct"] = float(quote["cp"]) / 100.0
            if isinstance(quote.get("h52"), (int, float)):
                out["week_52_high"] = float(quote["h52"])
            if isinstance(quote.get("l52"), (int, float)):
                out["week_52_low"] = float(quote["l52"])
            if isinstance(quote.get("v"), (int, float)):
                out["volume"] = int(round(float(quote["v"])))

    if len(nodes) > 2 and isinstance(nodes[2], dict) and nodes[2].get("data"):
        node2 = decode_sveltekit_data(nodes[2]["data"])
        if isinstance(node2, dict):
            valuation = _sa_items_map(node2.get("valuation"))
            dates = _sa_items_map(node2.get("dates"))
            shares = _sa_items_map(node2.get("shares"))
            ratios = _sa_items_map(node2.get("ratios"))
            ev_ratios = _sa_items_map(node2.get("evRatios"))
            fin_pos = _sa_items_map(node2.get("financialPosition"))
            eff = _sa_items_map(node2.get("financialEfficiency"))
            stock_px = _sa_items_map(node2.get("stockPrice"))
            short = _sa_items_map(node2.get("shortSelling"))
            income = _sa_items_map(node2.get("incomeStatement"))
            balance = _sa_items_map(node2.get("balanceSheet"))
            cashflow = _sa_items_map(node2.get("cashFlow"))
            margins = _sa_items_map(node2.get("margins"))
            divs = _sa_items_map(node2.get("dividends"))
            forecasts = _sa_items_map(node2.get("analystForecasts"))
            scores = _sa_items_map(node2.get("scores"))

            # Valuation & EV
            out["market_cap"] = _sa_pick_num(valuation, "marketcap")
            out["enterprise_value"] = _sa_pick_num(valuation, "enterpriseValue")

            # Dates
            out["earnings_date"] = _sa_pick_text(dates, "earningsdate")
            out["ex_div_date"] = _sa_pick_text(dates, "exdivdate")

            # Shares & ownership
            out["shares_outstanding"] = _sa_pick_num(shares, "sharesout")
            out["shares_float"] = _sa_pick_num(shares, "float")
            out["shares_change_yoy"] = _sa_pick_pct(shares, "sharesgrowthyoy")
            out["insider_ownership_pct"] = _sa_pick_pct(shares, "sharesInsiders")
            out["inst_ownership_pct"] = _sa_pick_pct(shares, "sharesInstitutions")

            # Ratios
            if ratios:
                out["has_ratios"] = True
                out["pe_ttm"] = _sa_pick_float(ratios, "pe")
                out["pe_fwd"] = _sa_pick_float(ratios, "peForward")
                out["ps_ttm"] = _sa_pick_float(ratios, "ps")
                out["ps_fwd"] = _sa_pick_float(ratios, "psForward")
                out["pb_ratio"] = _sa_pick_float(ratios, "pb")
                out["p_fcf"] = _sa_pick_float(ratios, "pfcf")
                if "pegRatio" in ratios:
                    raw_peg = ratios["pegRatio"][0].strip()
                    if raw_peg.lower() in {"n/a", "na", "nm", "-", "--"}:
                        out["peg_fwd"] = None
                        out["peg_fwd_explicit_na"] = True
                    else:
                        out["peg_fwd"] = _sa_pick_float(ratios, "pegRatio")
                        out["peg_fwd_explicit_na"] = False

            # EV ratios
            out["ev_sales"] = _sa_pick_float(ev_ratios, "evSales")
            out["ev_ebitda"] = _sa_pick_float(ev_ratios, "evEbitda")
            out["ev_ebit"] = _sa_pick_float(ev_ratios, "evEbit")
            out["ev_fcf"] = _sa_pick_float(ev_ratios, "evFcf")

            # Financial position & efficiency
            out["current_ratio"] = _sa_pick_float(fin_pos, "currentRatio")
            out["quick_ratio"] = _sa_pick_float(fin_pos, "quickRatio")
            out["debt_to_equity"] = _sa_pick_float(fin_pos, "debtEquity")
            out["debt_to_ebitda"] = _sa_pick_float(fin_pos, "debtEbitda")

            out["roe_ttm"] = _sa_pick_pct(eff, "roe")
            out["roa_ttm"] = _sa_pick_pct(eff, "roa")
            out["roic_ttm"] = _sa_pick_pct(eff, "roic")
            emp = _sa_pick_num(eff, "employees")
            if emp is not None:
                out["employees"] = int(round(emp))

            # Stock price & technicals
            out["beta"] = _sa_pick_float(stock_px, "beta")
            out["perf_1y"] = _sa_pick_pct(stock_px, "ch1y")
            out["sma_50"] = _sa_pick_float(stock_px, "sma50")
            out["sma_200"] = _sa_pick_float(stock_px, "sma200")
            out["rsi_14"] = _sa_pick_float(stock_px, "rsi")
            avg_vol = _sa_pick_num(stock_px, "averageVolume")
            if avg_vol is not None:
                out["avg_volume"] = int(round(avg_vol))

            # Short selling
            short_int = _sa_pick_num(short, "shortInterest")
            if short_int is not None:
                out["short_interest"] = int(round(short_int))
            out["short_pct_float"] = _sa_pick_pct(short, "shortFloat")
            out["short_ratio"] = _sa_pick_float(short, "shortRatio")

            # Income statement, balance sheet, cash flow, margins
            out["revenue_ttm"] = _sa_pick_num(income, "revenue")
            out["gross_profit_ttm"] = _sa_pick_num(income, "gp")
            out["operating_income_ttm"] = _sa_pick_num(income, "opinc")
            out["net_income_ttm"] = _sa_pick_num(income, "netinc")
            out["ebitda_ttm"] = _sa_pick_num(income, "ebitda")
            out["eps_ttm"] = _sa_pick_float(income, "eps")

            out["total_cash"] = _sa_pick_num(balance, "totalcash")
            out["total_debt"] = _sa_pick_num(balance, "debt")
            out["net_cash"] = _sa_pick_num(balance, "netcash")
            out["book_value_per_share"] = _sa_pick_float(balance, "bvps")

            out["operating_cash_flow"] = _sa_pick_num(cashflow, "ncfo")
            out["free_cash_flow"] = _sa_pick_num(cashflow, "fcf")
            out["fcf_per_share"] = _sa_pick_float(cashflow, "fcfps")

            out["gross_margin"] = _sa_pick_pct(margins, "grossMargin")
            out["operating_margin"] = _sa_pick_pct(margins, "operatingMargin")
            out["profit_margin"] = _sa_pick_pct(margins, "profitMargin")
            out["ebitda_margin"] = _sa_pick_pct(margins, "ebitdaMargin")
            out["fcf_margin"] = _sa_pick_pct(margins, "fcfMargin")

            # Dividends & yields
            out["div_rate_annual"] = _sa_pick_float(divs, "dps")
            div_yield = _sa_pick_pct(divs, "dividendYield")
            if div_yield is not None and div_yield > 0:
                out["div_yield_fwd"] = div_yield
            out["div_growth_yoy"] = _sa_pick_pct(divs, "dividendGrowth")
            div_years = _sa_pick_num(divs, "dividendGrowthYears")
            if div_years is not None:
                out["div_growth_years"] = int(round(div_years))
            out["payout_ratio"] = _sa_pick_pct(divs, "payoutRatio")
            out["buyback_yield"] = _sa_pick_pct(divs, "buybackYield")
            out["shareholder_yield"] = _sa_pick_pct(divs, "totalReturn")
            out["earnings_yield"] = _sa_pick_pct(divs, "earningsYield")
            out["fcf_yield"] = _sa_pick_pct(divs, "fcfYield")

            # Analyst forecasts & scores
            out["price_target"] = _sa_pick_float(forecasts, "priceTarget")
            out["price_target_upside"] = _sa_pick_pct(forecasts, "priceTargetChange")
            out["analyst_consensus"] = _sa_pick_text(forecasts, "analystRatings")
            acount = _sa_pick_num(forecasts, "analystCount")
            if acount is not None:
                out["analyst_count"] = int(round(acount))
            out["rev_growth_3y"] = _sa_pick_pct(forecasts, "revenue3y")
            out["eps_growth_3y"] = _sa_pick_pct(forecasts, "eps3y")

            out["altman_z_score"] = _sa_pick_float(scores, "zScore")
            fscore = _sa_pick_num(scores, "fScore")
            if fscore is not None:
                out["piotroski_f_score"] = int(round(fscore))

    return {k: v for k, v in out.items() if v is not None or k in {"peg_fwd", "peg_fwd_explicit_na", "has_ratios"}}


def parse_stockanalysis_forecast(payload: dict[str, Any]) -> dict[str, float]:
    """Extract S&P Global annual consensus EPS and revenue baselines from StockAnalysis forecast JSON."""
    nodes = payload.get("nodes")
    if not isinstance(nodes, list) or len(nodes) <= 2 or not isinstance(nodes[2], dict):
        return {}
    raw_data = nodes[2].get("data")
    if not raw_data:
        return {}
    node2 = decode_sveltekit_data(raw_data)
    if not isinstance(node2, dict):
        return {}

    annual = (node2.get("estimates") or {}).get("stats", {}).get("annual")
    if not isinstance(annual, dict):
        return {}

    out: dict[str, float] = {}
    mapping = (
        ("epsThis", "last", "sa_eps_last"),
        ("epsThis", "this", "sa_eps_fy0"),
        ("epsNext", "this", "sa_eps_fy1"),
        ("revenueThis", "last", "sa_rev_last"),
        ("revenueThis", "this", "sa_rev_fy0"),
        ("revenueNext", "this", "sa_rev_fy1"),
    )
    for section, field, out_key in mapping:
        blk = annual.get(section)
        if isinstance(blk, dict):
            val = blk.get(field)
            if isinstance(val, (int, float)):
                out[out_key] = float(val)
    return out


def _yraw(obj: Any, *keys: str) -> Any:
    cur = obj
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    if isinstance(cur, dict):
        return cur.get("raw")
    return cur


def _yfmt(obj: Any, *keys: str) -> str | None:
    cur = obj
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    if isinstance(cur, dict):
        val = cur.get("fmt")
        return str(val) if val is not None else None
    return str(cur) if cur is not None else None


def _normalize_yahoo_exchange(raw_code: Any, raw_name: Any) -> str | None:
    if raw_code:
        code = str(raw_code).upper()
        if code in _YAHOO_EXCHANGE_MAP:
            return _YAHOO_EXCHANGE_MAP[code]
    if raw_name:
        upper = str(raw_name).upper()
        if "NASDAQ" in upper:
            return "NASDAQ"
        if "NYSE ARCA" in upper or "NYSEARCA" in upper:
            return "NYSEARCA"
        if "NYSE" in upper:
            return "NYSE"
        if "AMEX" in upper:
            return "AMEX"
    return None


def parse_yahoo_quote_summary(result: dict[str, Any], fx_rate: float = 1.0) -> dict[str, Any]:
    """Extract normalized metrics from Yahoo Finance quoteSummary JSON."""
    if not isinstance(result, dict):
        return {}

    rate = fx_rate if fx_rate and fx_rate > 0 else 1.0
    price_blk = result.get("price") or {}
    summary_blk = result.get("summaryDetail") or {}
    stats_blk = result.get("defaultKeyStatistics") or {}
    fin_blk = result.get("financialData") or {}
    holders_blk = result.get("majorHoldersBreakdown") or {}
    profile_blk = result.get("assetProfile") or {}

    out: dict[str, Any] = {}
    name = price_blk.get("longName") or price_blk.get("shortName")
    if name:
        out["company_name"] = str(name)

    exchange = _normalize_yahoo_exchange(
        price_blk.get("exchange"),
        price_blk.get("exchangeName"),
    )
    if exchange:
        out["exchange"] = exchange

    quote_type = str(price_blk.get("quoteType") or "").lower()
    if quote_type:
        out["asset_type"] = quote_type

    if profile_blk.get("sector"):
        out["sector"] = str(profile_blk["sector"])
    if profile_blk.get("industry"):
        out["industry"] = str(profile_blk["industry"])
    if isinstance(profile_blk.get("fullTimeEmployees"), (int, float)):
        out["employees"] = int(round(float(profile_blk["fullTimeEmployees"])))

    if price_blk.get("currency"):
        out["quote_currency"] = str(price_blk["currency"]).upper()
    if fin_blk.get("financialCurrency"):
        out["financial_currency"] = str(fin_blk["financialCurrency"]).upper()

    reg_price = _yraw(price_blk, "regularMarketPrice")
    if isinstance(reg_price, (int, float)):
        out["price"] = float(reg_price)

    chg = _yraw(price_blk, "regularMarketChangePercent")
    if isinstance(chg, (int, float)):
        out["change_pct"] = float(chg)

    mcap = _yraw(price_blk, "marketCap") or _yraw(summary_blk, "marketCap")
    if isinstance(mcap, (int, float)):
        out["market_cap"] = float(mcap)

    vol = _yraw(price_blk, "regularMarketVolume") or _yraw(summary_blk, "volume")
    if isinstance(vol, (int, float)):
        out["volume"] = int(round(float(vol)))

    avg_vol = _yraw(summary_blk, "averageVolume")
    if isinstance(avg_vol, (int, float)):
        out["avg_volume"] = int(round(float(avg_vol)))

    w52h = _yraw(summary_blk, "fiftyTwoWeekHigh")
    if isinstance(w52h, (int, float)):
        out["week_52_high"] = float(w52h)

    w52l = _yraw(summary_blk, "fiftyTwoWeekLow")
    if isinstance(w52l, (int, float)):
        out["week_52_low"] = float(w52l)

    beta = _yraw(summary_blk, "beta") or _yraw(stats_blk, "beta")
    if isinstance(beta, (int, float)):
        out["beta"] = float(beta)

    # Check dividendYield -> ETF yield -> trailingAnnualDividendYield
    for y_key in ("dividendYield", "yield", "trailingAnnualDividendYield"):
        div_yield = _yraw(summary_blk, y_key)
        if isinstance(div_yield, (int, float)) and float(div_yield) > 0:
            out["div_yield_fwd"] = float(div_yield)
            break

    div_rate = _yraw(summary_blk, "dividendRate")
    if isinstance(div_rate, (int, float)) and float(div_rate) > 0:
        out["div_rate_annual"] = float(div_rate)

    ex_div_fmt = _yfmt(summary_blk, "exDividendDate")
    if ex_div_fmt:
        out["ex_div_date"] = ex_div_fmt

    t_pe = _yraw(summary_blk, "trailingPE")
    if isinstance(t_pe, (int, float)):
        out["pe_ttm"] = float(t_pe)

    f_pe = _yraw(summary_blk, "forwardPE") or _yraw(stats_blk, "forwardPE")
    if isinstance(f_pe, (int, float)):
        out["pe_fwd"] = float(f_pe)

    roe = _yraw(fin_blk, "returnOnEquity")
    if isinstance(roe, (int, float)):
        out["roe_ttm"] = float(roe)

    inst = _yraw(holders_blk, "institutionsPercentHeld")
    if not isinstance(inst, (int, float)):
        inst = _yraw(stats_blk, "heldPercentInstitutions")
    if isinstance(inst, (int, float)):
        out["inst_ownership_pct"] = float(inst)

    peg_fwd = _yraw(stats_blk, "pegRatio")
    if isinstance(peg_fwd, (int, float)):
        out["peg_fwd"] = float(peg_fwd)

    trends = result.get("earningsTrend", {}).get("trend") or []
    for item in trends:
        if not isinstance(item, dict):
            continue
        period = item.get("period")
        end_date = str(item.get("endDate") or "")
        year = int(end_date[:4]) if len(end_date) >= 4 and end_date[:4].isdigit() else None
        eps_val = _yraw(item, "earningsEstimate", "avg")
        rev_val = _yraw(item, "revenueEstimate", "avg")
        if period == "0q":
            if isinstance(eps_val, (int, float)):
                out["curr_qtr_eps_est"] = round(float(eps_val) / rate, 4)
            if isinstance(rev_val, (int, float)):
                out["curr_qtr_rev_est"] = float(rev_val) / rate
        elif period == "0y":
            if year is not None:
                out["fy0_year"] = year
            if isinstance(eps_val, (int, float)):
                out["eps_fy0"] = round(float(eps_val) / rate, 4)
            if isinstance(rev_val, (int, float)):
                out["rev_fy0"] = float(rev_val) / rate
        elif period == "+1y":
            if year is not None:
                out["fy1_year"] = year
            if isinstance(eps_val, (int, float)):
                out["eps_fy1"] = round(float(eps_val) / rate, 4)
            if isinstance(rev_val, (int, float)):
                out["rev_fy1"] = float(rev_val) / rate

    hist = result.get("earningsHistory", {}).get("history") or []
    if isinstance(hist, list) and hist:
        latest_hist = hist[-1]
        if isinstance(latest_hist, dict):
            qtr_eps = _yraw(latest_hist, "epsActual")
            if isinstance(qtr_eps, (int, float)):
                out["latest_qtr_eps"] = round(float(qtr_eps) / rate, 4)
            qtr_eps_est = _yraw(latest_hist, "epsEstimate")
            if isinstance(qtr_eps_est, (int, float)):
                out["latest_qtr_eps_est"] = round(float(qtr_eps_est) / rate, 4)
            qtr_surp = _yraw(latest_hist, "surprisePercent")
            if isinstance(qtr_surp, (int, float)):
                out["latest_qtr_surprise_pct"] = float(qtr_surp)
            qtr_period = _yfmt(latest_hist, "quarter")
            if qtr_period:
                out["latest_qtr_period"] = qtr_period

    inc_qtr = result.get("incomeStatementHistoryQuarterly", {}).get("incomeStatementHistory") or []
    if isinstance(inc_qtr, list) and inc_qtr:
        latest_inc = inc_qtr[0]
        if isinstance(latest_inc, dict):
            qtr_rev = _yraw(latest_inc, "totalRevenue")
            if isinstance(qtr_rev, (int, float)):
                out["latest_qtr_rev"] = float(qtr_rev) / rate
            if not out.get("latest_qtr_period"):
                end_fmt = _yfmt(latest_inc, "endDate")
                if end_fmt:
                    out["latest_qtr_period"] = end_fmt

    return out


def _extract_embedded_json_array(html: str, marker: str) -> list[dict[str, Any]]:
    idx = html.find(marker)
    if idx == -1:
        return []
    start = html.find("[", idx + len(marker))
    if start == -1:
        return []
    try:
        parsed, _ = _JSON_DECODER.raw_decode(html, start)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def parse_wallstreetzen_html(html: str) -> dict[str, dict[int, float]]:
    """Extract multi-year EPS and revenue forecasts from WallStreetZen forecast HTML."""
    eps_by_year: dict[int, float] = {}
    rev_by_year: dict[int, float] = {}

    for row in _extract_embedded_json_array(html, '"forecastedEarnings":'):
        if not isinstance(row, dict):
            continue
        year = row.get("periodFiscalYear")
        val = row.get("earningsPerShareMean")
        if val is None:
            val = row.get("earningsPerShare")
        if isinstance(year, int) and val is not None:
            try:
                eps_by_year[year] = float(val)
            except (TypeError, ValueError):
                pass

    for row in _extract_embedded_json_array(html, '"forecastedRevenue":'):
        if not isinstance(row, dict):
            continue
        year = row.get("periodFiscalYear")
        val = row.get("salesMean")
        if isinstance(year, int) and val is not None:
            try:
                rev_by_year[year] = float(val) * 1_000_000.0
            except (TypeError, ValueError):
                pass

    return {"eps_by_year": eps_by_year, "rev_by_year": rev_by_year}


def _align_metric_series(
    fy0_year: int | None,
    fy1_year: int | None,
    yh_y0: float | None,
    yh_y1: float | None,
    wsz_by_year: dict[int, float],
    fx_rate: float,
    round_digits: int | None = None,
) -> tuple[float | None, float | None, float | None]:
    rate = fx_rate if fx_rate and fx_rate > 0 else 1.0

    def _fmt(v: float | None) -> float | None:
        if v is None:
            return None
        return round(v, round_digits) if round_digits is not None else v

    if not wsz_by_year:
        return _fmt(yh_y0), _fmt(yh_y1), None

    sorted_years = sorted(wsz_by_year.keys())

    if fy0_year is None and fy1_year is None:
        vals = [wsz_by_year[yr] / rate for yr in sorted_years[:3]]
        while len(vals) < 3:
            vals.append(None)
        return _fmt(vals[0]), _fmt(vals[1]), _fmt(vals[2])

    target_y2 = (fy1_year + 1) if fy1_year is not None else (fy0_year + 2 if fy0_year is not None else None)
    y0 = yh_y0 if yh_y0 is not None else (
        wsz_by_year[fy0_year] / rate if fy0_year in wsz_by_year else None
    )
    y1 = yh_y1 if yh_y1 is not None else (
        wsz_by_year[fy1_year] / rate if fy1_year in wsz_by_year else None
    )

    y2: float | None = None
    if target_y2 is not None and target_y2 in wsz_by_year:
        wsz_y2 = wsz_by_year[target_y2]
        raw_y2 = wsz_y2 / rate
        wsz_y1 = wsz_by_year.get(fy1_year) if fy1_year is not None else None
        if y1 is not None and y1 > 0 and wsz_y1 is not None and wsz_y1 > 0:
            wsz_y1_converted = wsz_y1 / rate
            rel_diff = abs(wsz_y1_converted - y1) / y1
            if rel_diff > 0.10:
                y2 = y1 * (wsz_y2 / wsz_y1)
            else:
                y2 = raw_y2
        else:
            y2 = raw_y2

    return _fmt(y0), _fmt(y1), _fmt(y2)


def merge_fy2_estimates(
    yahoo_data: dict[str, Any],
    wsz_data: dict[str, dict[int, float]],
    sa_stats: dict[str, Any] | None = None,
    sa_forecast: dict[str, float] | None = None,
    fx_rate: float = 1.0,
) -> dict[str, float | None]:
    """Align FY0/FY+1/FY+2 EPS and Revenue estimates across Yahoo, S&P Global (SA), and WallStreetZen."""
    rate = fx_rate if fx_rate and fx_rate > 0 else 1.0
    stats = sa_stats or {}
    forecast = sa_forecast or {}

    def _sa_val(key: str) -> float | None:
        v = forecast.get(key)
        return (float(v) / rate) if isinstance(v, (int, float)) else None

    fy0_year = yahoo_data.get("fy0_year")
    fy1_year = yahoo_data.get("fy1_year")

    yh_eps0 = _first_not_none(yahoo_data.get("eps_fy0"), _sa_val("sa_eps_fy0"))
    yh_eps1 = _first_not_none(yahoo_data.get("eps_fy1"), _sa_val("sa_eps_fy1"))
    yh_rev0 = _first_not_none(yahoo_data.get("rev_fy0"), _sa_val("sa_rev_fy0"))
    yh_rev1 = _first_not_none(yahoo_data.get("rev_fy1"), _sa_val("sa_rev_fy1"))

    eps0, eps1, wsz_eps2 = _align_metric_series(
        fy0_year=fy0_year,
        fy1_year=fy1_year,
        yh_y0=yh_eps0,
        yh_y1=yh_eps1,
        wsz_by_year=wsz_data.get("eps_by_year") or {},
        fx_rate=rate,
        round_digits=4,
    )
    rev0, rev1, wsz_rev2 = _align_metric_series(
        fy0_year=fy0_year,
        fy1_year=fy1_year,
        yh_y0=yh_rev0,
        yh_y1=yh_rev1,
        wsz_by_year=wsz_data.get("rev_by_year") or {},
        fx_rate=rate,
        round_digits=None,
    )

    sa_rev_last = _sa_val("sa_rev_last")
    rev_g3y = stats.get("rev_growth_3y")
    sp_rev2: float | None = None
    if (
        sa_rev_last is not None
        and sa_rev_last > 0
        and isinstance(rev_g3y, (int, float))
        and rev_g3y > -1.0
    ):
        sp_rev2 = sa_rev_last * ((1.0 + float(rev_g3y)) ** 3)
    rev2 = _first_not_none(sp_rev2, wsz_rev2)

    sa_eps_last = _sa_val("sa_eps_last")
    sa_eps_fy0 = _sa_val("sa_eps_fy0")
    eps_g3y = stats.get("eps_growth_3y")
    sp_eps2: float | None = None
    if (
        sa_eps_last is not None
        and sa_eps_last > 0
        and isinstance(eps_g3y, (int, float))
        and eps_g3y > -1.0
    ):
        sp_eps2 = round(sa_eps_last * ((1.0 + float(eps_g3y)) ** 3), 4)

    agrees = (
        sa_eps_fy0 is not None
        and sa_eps_fy0 > 0
        and eps0 is not None
        and eps0 > 0
        and abs(sa_eps_fy0 - eps0) / eps0 <= 0.10
    )
    if sp_eps2 is not None and (agrees or eps0 is None):
        eps2: float | None = sp_eps2
    else:
        eps2 = _first_not_none(wsz_eps2, sp_eps2)

    return {
        "eps_fy0": eps0,
        "eps_fy1": eps1,
        "eps_fy2": eps2,
        "rev_fy0": rev0,
        "rev_fy1": rev1,
        "rev_fy2": rev2,
    }


def parse_tradingview_scan(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Parse batched TradingView scanner response keyed by uppercase ticker symbol."""
    rows = payload.get("data")
    if not isinstance(rows, list):
        return {}

    mapped: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        full_sym = str(row.get("s") or "")
        cols = row.get("d")
        if not isinstance(cols, list) or len(cols) < len(_TV_COLUMNS):
            continue
        ticker = full_sym.split(":", 1)[-1].upper() if ":" in full_sym else str(cols[0] or "").upper()
        if not ticker or ticker in mapped:
            continue

        raw = dict(zip(_TV_COLUMNS, cols))
        parsed: dict[str, Any] = {}

        if raw.get("sector"):
            parsed["sector"] = str(raw["sector"])
        if raw.get("industry"):
            parsed["industry"] = str(raw["industry"])

        def _num(key: str) -> float | None:
            v = raw.get(key)
            return float(v) if isinstance(v, (int, float)) else None

        def _pct(key: str) -> float | None:
            v = raw.get(key)
            return float(v) / 100.0 if isinstance(v, (int, float)) else None

        parsed["price"] = _num("close")
        parsed["change_pct"] = _pct("change")
        parsed["market_cap"] = _num("market_cap_basic")
        parsed["enterprise_value"] = _num("enterprise_value_fq")
        parsed["pe_ttm"] = _num("price_earnings_ttm")
        parsed["pb_ratio"] = _num("price_book_fq")
        parsed["ps_ttm"] = _num("price_sales_current")
        parsed["ev_ebitda"] = _num("enterprise_value_ebitda_ttm")
        peg = _num("price_earnings_growth_ttm")
        if peg is not None and peg >= 0:
            parsed["peg_ttm"] = peg
        parsed["p_fcf"] = _num("price_free_cash_flow_ttm")
        parsed["gross_margin"] = _pct("gross_margin")
        parsed["operating_margin"] = _pct("operating_margin")
        parsed["profit_margin"] = _pct("after_tax_margin")
        parsed["roe_ttm"] = _pct("return_on_equity")
        parsed["roa_ttm"] = _pct("return_on_assets")
        parsed["debt_to_equity"] = _num("debt_to_equity")
        parsed["current_ratio"] = _num("current_ratio")
        parsed["quick_ratio"] = _num("quick_ratio")
        parsed["free_cash_flow"] = _num("free_cash_flow_ttm")

        div_pct = _pct("dividends_yield_current")
        if div_pct is not None and div_pct > 0:
            parsed["div_yield_fwd"] = div_pct

        parsed["payout_ratio"] = _pct("dividend_payout_ratio_ttm")
        parsed["week_52_high"] = _num("price_52_week_high")
        parsed["week_52_low"] = _num("price_52_week_low")
        parsed["beta"] = _num("beta_1_year")
        vol = _num("volume")
        if vol is not None:
            parsed["volume"] = int(round(vol))
        avg_vol = _num("average_volume_30d_calc")
        if avg_vol is not None:
            parsed["avg_volume"] = int(round(avg_vol))

        parsed["perf_1w"] = _pct("Perf.W")
        parsed["perf_1m"] = _pct("Perf.1M")
        parsed["perf_3m"] = _pct("Perf.3M")
        parsed["perf_6m"] = _pct("Perf.6M")
        parsed["perf_ytd"] = _pct("Perf.YTD")
        parsed["perf_1y"] = _pct("Perf.Y")
        parsed["rsi_14"] = _num("RSI")
        parsed["sma_50"] = _num("SMA50")
        parsed["sma_200"] = _num("SMA200")
        parsed["tv_rating"] = map_tv_recommend(_num("Recommend.All"))
        parsed["latest_qtr_eps"] = _num("earnings_per_share_fq")
        parsed["latest_qtr_rev"] = _num("total_revenue_fq")

        mapped[ticker] = {k: v for k, v in parsed.items() if v is not None}

    return mapped


def parse_yahoo_search_results(payload: dict[str, Any], limit: int = 8) -> list[dict[str, str]]:
    """Parse Yahoo Finance search JSON, prioritizing US Equity/ETF tickers."""
    quotes = payload.get("quotes")
    if not isinstance(quotes, list):
        return []

    us_like: list[dict[str, str]] = []
    intl: list[dict[str, str]] = []
    seen: set[str] = set()

    for q in quotes:
        if not isinstance(q, dict):
            continue
        qtype = str(q.get("quoteType") or "").upper()
        if qtype not in ("EQUITY", "ETF"):
            continue
        sym = str(q.get("symbol") or "").strip().upper()
        if not sym or sym in seen:
            continue
        seen.add(sym)

        entry = {
            "symbol": sym,
            "name": str(q.get("longname") or q.get("shortname") or sym),
            "exchange": str(q.get("exchDisp") or q.get("exchange") or ""),
            "type": str(q.get("typeDisp") or qtype.title()),
        }
        # Foreign exchange listings on Yahoo usually have a dotted suffix (e.g., APC.DE, APC.F)
        if "." in sym and not sym.endswith((".A", ".B", ".C")):
            intl.append(entry)
        else:
            us_like.append(entry)

    return (us_like + intl)[: max(1, limit)]


def parse_stockanalysis_search_results(
    payload: dict[str, Any],
    limit: int = 8,
) -> list[dict[str, str]]:
    """Parse StockAnalysis /api/search JSON for US stocks and ETFs."""
    items = payload.get("data")
    if not isinstance(items, list):
        return []

    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        t = str(item.get("t") or "").lower()
        if t not in ("s", "e"):
            continue
        sym = str(item.get("s") or "").strip().upper()
        if not sym or sym in seen:
            continue
        seen.add(sym)
        results.append(
            {
                "symbol": sym,
                "name": str(item.get("n") or sym),
                "exchange": "US",
                "type": "ETF" if t == "e" else "Equity",
            }
        )
        if len(results) >= max(1, limit):
            break
    return results


def normalize_institutional_ownership(
    inst_pct: float | None,
    insider_pct: float | None = None,
) -> float | None:
    """Cap institutional ownership so total reported ownership never exceeds 100%."""
    if inst_pct is None:
        return None
    val = max(0.0, float(inst_pct))
    cap = max(0.0, 1.0 - max(0.0, float(insider_pct))) if insider_pct is not None else 1.0
    if val > cap:
        return round(cap, 6)
    return val


def parse_nasdaq_forward_eps_cagr(payload: dict[str, Any]) -> float | None:
    """Compute forward multi-year consensus EPS CAGR from Nasdaq yearlyForecast rows."""
    rows = ((payload.get("data") or {}).get("yearlyForecast") or {}).get("rows")
    if not isinstance(rows, list):
        return None

    vals: list[float] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        eps = row.get("consensusEPSForecast")
        if isinstance(eps, (int, float)):
            vals.append(float(eps))

    if len(vals) < 3:
        return None

    first, last = vals[0], vals[-1]
    if first <= 0:
        return None
    if last <= 0:
        return -1.0
    return (last / first) ** (1.0 / (len(vals) - 1)) - 1.0


class LiveMarketDataProvider(BaseDataProvider):
    """Live provider combining StockAnalysis, Yahoo Finance, TradingView, and WallStreetZen."""

    name = "live"
    is_demo = False

    def __init__(self, timeout: float = 15.0) -> None:
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None
        self._client_lock = asyncio.Lock()
        self._crumb: str | None = None
        self._crumb_expires: float = 0.0
        self._crumb_lock = asyncio.Lock()
        self._fx_cache: dict[str, tuple[float, float]] = {}
        self._search_cache: dict[tuple[str, int], tuple[float, list[dict[str, str]]]] = {}

    async def _get_client(self) -> httpx.AsyncClient:
        async with self._client_lock:
            if self._client is None or self._client.is_closed:
                self._client = httpx.AsyncClient(
                    timeout=self.timeout,
                    follow_redirects=True,
                    headers=_DEFAULT_HEADERS,
                )
            return self._client

    async def aclose(self) -> None:
        """Close the underlying HTTP client."""
        async with self._client_lock:
            if self._client is not None and not self._client.is_closed:
                await self._client.aclose()
                self._client = None

    async def _get_yahoo_crumb(
        self,
        client: httpx.AsyncClient,
        force_refresh: bool = False,
    ) -> str | None:
        now = time.monotonic()
        if not force_refresh and self._crumb and now < self._crumb_expires:
            return self._crumb

        async with self._crumb_lock:
            now = time.monotonic()
            if not force_refresh and self._crumb and now < self._crumb_expires:
                return self._crumb
            try:
                await client.get("https://fc.yahoo.com")
                resp = await client.get("https://query1.finance.yahoo.com/v1/test/getcrumb")
                if resp.status_code == 200 and resp.text.strip():
                    self._crumb = resp.text.strip()
                    self._crumb_expires = time.monotonic() + 1800.0
                    return self._crumb
            except Exception:
                return None
        return None

    async def _get_fx_rate(
        self,
        client: httpx.AsyncClient,
        quote_currency: str | None,
        financial_currency: str | None,
    ) -> float:
        if not quote_currency or not financial_currency:
            return 1.0
        q = quote_currency.upper()
        f = financial_currency.upper()
        if q == f:
            return 1.0

        pair = f"{f}=X" if q == "USD" else f"{q}{f}=X"
        now = time.monotonic()
        cached = self._fx_cache.get(pair)
        if cached is not None and now < cached[0]:
            return cached[1]

        try:
            resp = await client.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{pair}",
                params={"interval": "1d", "range": "1d"},
            )
            if resp.status_code == 200:
                meta = resp.json().get("chart", {}).get("result", [{}])[0].get("meta", {})
                rate = meta.get("regularMarketPrice")
                if isinstance(rate, (int, float)) and float(rate) > 0:
                    val = float(rate)
                    self._fx_cache[pair] = (time.monotonic() + 3600.0, val)
                    return val
        except Exception:
            pass
        return 1.0

    async def _fetch_stockanalysis(
        self,
        client: httpx.AsyncClient,
        symbol: str,
    ) -> dict[str, Any]:
        slug = symbol.lower()
        for prefix in ("stocks", "etf"):
            url = f"https://stockanalysis.com/{prefix}/{slug}/statistics/__data.json"
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    parsed = parse_stockanalysis_statistics(resp.json())
                    if parsed:
                        return parsed
            except Exception:
                continue
        return {}

    async def _fetch_stockanalysis_forecast(
        self,
        client: httpx.AsyncClient,
        symbol: str,
    ) -> dict[str, float]:
        slug = symbol.lower()
        url = f"https://stockanalysis.com/stocks/{slug}/forecast/__data.json"
        try:
            resp = await client.get(url)
            if resp.status_code == 200:
                return parse_stockanalysis_forecast(resp.json())
        except Exception:
            pass
        return {}

    async def _fetch_yahoo(
        self,
        client: httpx.AsyncClient,
        symbol: str,
    ) -> tuple[dict[str, Any], float]:
        yahoo_sym = symbol.replace(".", "-")
        modules = (
            "assetProfile,price,summaryDetail,defaultKeyStatistics,financialData,"
            "earningsTrend,earningsHistory,majorHoldersBreakdown,"
            "incomeStatementHistoryQuarterly"
        )
        crumb = await self._get_yahoo_crumb(client)
        if not crumb:
            return {}, 1.0

        url = f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{yahoo_sym}"
        for attempt in range(2):
            try:
                resp = await client.get(url, params={"modules": modules, "crumb": crumb})
                if resp.status_code in (401, 403) and attempt == 0:
                    crumb = await self._get_yahoo_crumb(client, force_refresh=True)
                    if not crumb:
                        return {}, 1.0
                    continue
                if resp.status_code != 200:
                    return {}, 1.0
                results = resp.json().get("quoteSummary", {}).get("result") or []
                if not results:
                    return {}, 1.0
                raw_result = results[0]
                quote_ccy = raw_result.get("price", {}).get("currency")
                fin_ccy = raw_result.get("financialData", {}).get("financialCurrency")
                fx_rate = await self._get_fx_rate(client, quote_ccy, fin_ccy)
                return parse_yahoo_quote_summary(raw_result, fx_rate=fx_rate), fx_rate
            except Exception:
                return {}, 1.0
        return {}, 1.0

    async def _fetch_tradingview_batch(
        self,
        client: httpx.AsyncClient,
        symbol_exchanges: dict[str, str | None],
    ) -> dict[str, dict[str, Any]]:
        tickers: list[str] = []
        for sym, exch in symbol_exchanges.items():
            tv_sym = sym.replace("-", ".")
            if exch and exch in _WSZ_EXCHANGE_SLUGS:
                tickers.append(f"{exch}:{tv_sym}")
            else:
                tickers.append(f"NASDAQ:{tv_sym}")
                tickers.append(f"NYSE:{tv_sym}")

        if not tickers:
            return {}

        try:
            resp = await client.post(
                "https://scanner.tradingview.com/america/scan",
                json={"symbols": {"tickers": tickers}, "columns": _TV_COLUMNS},
            )
            if resp.status_code == 200:
                return parse_tradingview_scan(resp.json())
        except Exception:
            pass
        return {}

    async def _fetch_wallstreetzen(
        self,
        client: httpx.AsyncClient,
        symbol: str,
        exchange: str | None,
    ) -> dict[str, dict[int, float]]:
        exch_slugs: list[str] = []
        if exchange and exchange.upper() in _WSZ_EXCHANGE_SLUGS:
            exch_slugs.append(_WSZ_EXCHANGE_SLUGS[exchange.upper()])
        else:
            exch_slugs.extend(["nasdaq", "nyse"])

        sym_slugs = [symbol.lower().replace(".", "-")]
        if "." in symbol:
            sym_slugs.append(symbol.lower())

        for exch_slug in exch_slugs:
            for sym_slug in sym_slugs:
                url = f"https://www.wallstreetzen.com/stocks/us/{exch_slug}/{sym_slug}/stock-forecast"
                try:
                    resp = await client.get(url)
                    if resp.status_code == 200:
                        parsed = parse_wallstreetzen_html(resp.text)
                        if parsed["eps_by_year"] or parsed["rev_by_year"]:
                            return parsed
                except Exception:
                    continue
        return {"eps_by_year": {}, "rev_by_year": {}}

    async def _fetch_nasdaq_forward_eps_cagr(
        self,
        client: httpx.AsyncClient,
        symbol: str,
    ) -> float | None:
        nasdaq_sym = symbol.upper().replace("-", ".")
        url = f"https://api.nasdaq.com/api/analyst/{nasdaq_sym}/earnings-forecast"
        try:
            resp = await client.get(
                url,
                headers={
                    "Origin": "https://www.nasdaq.com",
                    "Referer": "https://www.nasdaq.com/",
                },
                timeout=8.0,
            )
            if resp.status_code == 200:
                return parse_nasdaq_forward_eps_cagr(resp.json())
        except Exception:
            pass
        return None

    async def search_symbols(self, query: str, limit: int = 8) -> list[dict[str, str]]:
        """Search stock and ETF symbols via Yahoo Finance with StockAnalysis fallback."""
        cleaned = query.strip().lstrip("$")
        if not cleaned:
            return []

        capped = max(1, min(limit, 20))
        cache_key = (cleaned.lower(), capped)
        now = time.monotonic()
        cached = self._search_cache.get(cache_key)
        if cached is not None and now < cached[0]:
            return cached[1]

        client = await self._get_client()
        results: list[dict[str, str]] = []

        try:
            resp = await client.get(
                "https://query1.finance.yahoo.com/v1/finance/search",
                params={
                    "q": cleaned,
                    "quotesCount": max(capped * 2, 12),
                    "newsCount": 0,
                },
            )
            if resp.status_code == 200:
                results = parse_yahoo_search_results(resp.json(), limit=capped)
        except Exception:
            results = []

        if not results:
            try:
                sa_resp = await client.get(
                    "https://stockanalysis.com/api/search",
                    params={"q": cleaned},
                )
                if sa_resp.status_code == 200:
                    results = parse_stockanalysis_search_results(sa_resp.json(), limit=capped)
            except Exception:
                results = []

        if results:
            self._search_cache[cache_key] = (time.monotonic() + 600.0, results)
        return results

    async def fetch_symbol(self, symbol: str) -> dict[str, Any]:
        """Fetch live metrics for a single symbol via the shared batch pipeline."""
        results = await self.fetch_batch([symbol], concurrency=1)
        result = results[symbol]
        if isinstance(result, Exception):
            raise result
        return result

    async def fetch_batch(
        self,
        symbols: list[str],
        concurrency: int = 8,
    ) -> dict[str, dict[str, Any] | Exception]:
        """Fetch and merge metrics across all four public sources for a batch of symbols."""
        if not symbols:
            return {}

        client = await self._get_client()
        semaphore = asyncio.Semaphore(max(1, concurrency))

        async def _fetch_primary(
            sym: str,
        ) -> tuple[str, dict[str, Any], dict[str, float], dict[str, Any], float]:
            async with semaphore:
                sa_task = self._fetch_stockanalysis(client, sym)
                sa_fc_task = self._fetch_stockanalysis_forecast(client, sym)
                yh_task = self._fetch_yahoo(client, sym)
                sa_data, sa_fc, (yh_data, fx_rate) = await asyncio.gather(sa_task, sa_fc_task, yh_task)
                return sym, sa_data, sa_fc, yh_data, fx_rate

        primary_results = await asyncio.gather(*(_fetch_primary(sym) for sym in symbols))

        symbol_exchanges: dict[str, str | None] = {}
        primary_map: dict[str, tuple[dict[str, Any], dict[str, float], dict[str, Any], float]] = {}
        for sym, sa_data, sa_fc, yh_data, fx_rate in primary_results:
            primary_map[sym] = (sa_data, sa_fc, yh_data, fx_rate)
            symbol_exchanges[sym] = sa_data.get("exchange") or yh_data.get("exchange")

        async def _fetch_wsz_for(sym: str) -> tuple[str, dict[str, dict[int, float]]]:
            sa_data, _, yh_data, _ = primary_map[sym]
            asset_type = sa_data.get("asset_type") or yh_data.get("asset_type")
            has_identity = bool(sa_data or yh_data)
            if not has_identity or asset_type == "etf":
                return sym, {"eps_by_year": {}, "rev_by_year": {}}
            async with semaphore:
                return sym, await self._fetch_wallstreetzen(client, sym, symbol_exchanges[sym])

        async def _fetch_nasdaq_for(sym: str) -> tuple[str, float | None]:
            sa_data, _, yh_data, _ = primary_map[sym]
            asset_type = sa_data.get("asset_type") or yh_data.get("asset_type")
            has_identity = bool(sa_data or yh_data)
            if not has_identity or asset_type == "etf":
                return sym, None
            async with semaphore:
                return sym, await self._fetch_nasdaq_forward_eps_cagr(client, sym)

        tv_task = self._fetch_tradingview_batch(client, symbol_exchanges)
        wsz_tasks = [_fetch_wsz_for(sym) for sym in symbols]
        nasdaq_tasks = [_fetch_nasdaq_for(sym) for sym in symbols]
        tv_map, *secondary_list = await asyncio.gather(tv_task, *wsz_tasks, *nasdaq_tasks)
        split_idx = len(symbols)
        wsz_map = dict(secondary_list[:split_idx])
        nasdaq_cagr_map = dict(secondary_list[split_idx:])

        merged: dict[str, dict[str, Any] | Exception] = {}
        for sym in symbols:
            sa_data, sa_fc, yh_data, fx_rate = primary_map[sym]
            tv_data = tv_map.get(sym.upper()) or tv_map.get(sym.replace("-", ".").upper()) or {}
            wsz_data = wsz_map.get(sym, {"eps_by_year": {}, "rev_by_year": {}})
            nasdaq_fwd_cagr = nasdaq_cagr_map.get(sym)

            price = _first_not_none(sa_data.get("price"), yh_data.get("price"), tv_data.get("price"))
            company_name = _first_not_none(sa_data.get("company_name"), yh_data.get("company_name"))

            if price is None and not company_name and not tv_data:
                merged[sym] = ValueError(f"Symbol '{sym}' not found")
                continue

            estimates = merge_fy2_estimates(
                yh_data,
                wsz_data,
                sa_stats=sa_data,
                sa_forecast=sa_fc,
                fx_rate=fx_rate,
            )

            eps_fy0 = estimates["eps_fy0"]
            sa_pe_fwd = (
                round(float(price) / float(eps_fy0), 2)
                if (isinstance(price, (int, float)) and price > 0 and isinstance(eps_fy0, (int, float)) and eps_fy0 > 0)
                else None
            )
            pe_fwd = _first_not_none(sa_pe_fwd, sa_data.get("pe_fwd"), yh_data.get("pe_fwd"))

            if sa_data.get("peg_fwd_explicit_na"):
                peg_fwd = None
            elif pe_fwd is not None and pe_fwd > 0 and nasdaq_fwd_cagr is not None:
                peg_fwd = round(float(pe_fwd) / (float(nasdaq_fwd_cagr) * 100.0), 2) if nasdaq_fwd_cagr > 0 else None
            elif sa_data.get("has_ratios") and sa_data.get("peg_fwd") is not None:
                peg_fwd = sa_data.get("peg_fwd")
            else:
                peg_fwd = yh_data.get("peg_fwd")

            div_rate_annual = _first_not_none(
                sa_data.get("div_rate_annual"),
                yh_data.get("div_rate_annual"),
            )
            live_div_yield = (
                float(div_rate_annual) / float(price)
                if (
                    isinstance(div_rate_annual, (int, float))
                    and div_rate_annual > 0
                    and isinstance(price, (int, float))
                    and price > 0
                )
                else None
            )

            raw_inst = _first_not_none(
                sa_data.get("inst_ownership_pct"),
                yh_data.get("inst_ownership_pct"),
            )
            inst_ownership_pct = normalize_institutional_ownership(
                raw_inst,
                sa_data.get("insider_ownership_pct"),
            )

            merged[sym] = {
                # Core 17
                "symbol": sym,
                "company_name": company_name or sym,
                "price": price,
                "div_yield_fwd": _first_not_none(
                    live_div_yield,
                    sa_data.get("div_yield_fwd"),
                    yh_data.get("div_yield_fwd"),
                    tv_data.get("div_yield_fwd"),
                ),
                "eps_fy0": estimates["eps_fy0"],
                "eps_fy1": estimates["eps_fy1"],
                "eps_fy2": estimates["eps_fy2"],
                "rev_fy0": estimates["rev_fy0"],
                "rev_fy1": estimates["rev_fy1"],
                "rev_fy2": estimates["rev_fy2"],
                "roe_ttm": _first_not_none(
                    sa_data.get("roe_ttm"),
                    yh_data.get("roe_ttm"),
                    tv_data.get("roe_ttm"),
                ),
                "inst_ownership_pct": inst_ownership_pct,
                "peg_ttm": tv_data.get("peg_ttm"),
                "peg_fwd": peg_fwd,
                "latest_qtr_eps": _first_not_none(
                    yh_data.get("latest_qtr_eps"),
                    tv_data.get("latest_qtr_eps"),
                ),
                "latest_qtr_rev": _first_not_none(
                    yh_data.get("latest_qtr_rev"),
                    tv_data.get("latest_qtr_rev"),
                ),
                "latest_qtr_period": yh_data.get("latest_qtr_period"),
                # Overview
                "exchange": _first_not_none(sa_data.get("exchange"), yh_data.get("exchange")),
                "sector": _first_not_none(yh_data.get("sector"), tv_data.get("sector")),
                "industry": _first_not_none(yh_data.get("industry"), tv_data.get("industry")),
                "employees": _first_not_none(sa_data.get("employees"), yh_data.get("employees")),
                # Price & Range
                "change_pct": _first_not_none(
                    sa_data.get("change_pct"),
                    yh_data.get("change_pct"),
                    tv_data.get("change_pct"),
                ),
                "week_52_high": _first_not_none(
                    sa_data.get("week_52_high"),
                    yh_data.get("week_52_high"),
                    tv_data.get("week_52_high"),
                ),
                "week_52_low": _first_not_none(
                    sa_data.get("week_52_low"),
                    yh_data.get("week_52_low"),
                    tv_data.get("week_52_low"),
                ),
                "market_cap": _first_not_none(
                    sa_data.get("market_cap"),
                    yh_data.get("market_cap"),
                    tv_data.get("market_cap"),
                ),
                "enterprise_value": _first_not_none(
                    sa_data.get("enterprise_value"),
                    tv_data.get("enterprise_value"),
                ),
                "volume": _first_not_none(
                    sa_data.get("volume"),
                    yh_data.get("volume"),
                    tv_data.get("volume"),
                ),
                "avg_volume": _first_not_none(
                    sa_data.get("avg_volume"),
                    yh_data.get("avg_volume"),
                    tv_data.get("avg_volume"),
                ),
                # Estimates & Quarter extended
                "eps_growth_3y": sa_data.get("eps_growth_3y"),
                "rev_growth_3y": sa_data.get("rev_growth_3y"),
                "curr_qtr_eps_est": yh_data.get("curr_qtr_eps_est"),
                "curr_qtr_rev_est": yh_data.get("curr_qtr_rev_est"),
                "earnings_date": sa_data.get("earnings_date"),
                "latest_qtr_eps_est": yh_data.get("latest_qtr_eps_est"),
                "latest_qtr_surprise_pct": yh_data.get("latest_qtr_surprise_pct"),
                # Dividends & Yield
                "div_rate_annual": _first_not_none(
                    sa_data.get("div_rate_annual"),
                    yh_data.get("div_rate_annual"),
                ),
                "payout_ratio": _first_not_none(
                    sa_data.get("payout_ratio"),
                    tv_data.get("payout_ratio"),
                ),
                "div_growth_yoy": sa_data.get("div_growth_yoy"),
                "div_growth_years": sa_data.get("div_growth_years"),
                "buyback_yield": sa_data.get("buyback_yield"),
                "shareholder_yield": sa_data.get("shareholder_yield"),
                "ex_div_date": _first_not_none(
                    sa_data.get("ex_div_date"),
                    yh_data.get("ex_div_date"),
                ),
                # Valuation
                "pe_ttm": _first_not_none(
                    sa_data.get("pe_ttm"),
                    yh_data.get("pe_ttm"),
                    tv_data.get("pe_ttm"),
                ),
                "pe_fwd": pe_fwd,
                "ps_ttm": _first_not_none(sa_data.get("ps_ttm"), tv_data.get("ps_ttm")),
                "ps_fwd": sa_data.get("ps_fwd"),
                "pb_ratio": _first_not_none(sa_data.get("pb_ratio"), tv_data.get("pb_ratio")),
                "p_fcf": _first_not_none(sa_data.get("p_fcf"), tv_data.get("p_fcf")),
                "ev_sales": sa_data.get("ev_sales"),
                "ev_ebitda": _first_not_none(sa_data.get("ev_ebitda"), tv_data.get("ev_ebitda")),
                "ev_ebit": sa_data.get("ev_ebit"),
                "ev_fcf": sa_data.get("ev_fcf"),
                "earnings_yield": sa_data.get("earnings_yield"),
                "fcf_yield": sa_data.get("fcf_yield"),
                # Profitability & Margins
                "roa_ttm": _first_not_none(sa_data.get("roa_ttm"), tv_data.get("roa_ttm")),
                "roic_ttm": sa_data.get("roic_ttm"),
                "gross_margin": _first_not_none(
                    sa_data.get("gross_margin"),
                    tv_data.get("gross_margin"),
                ),
                "operating_margin": _first_not_none(
                    sa_data.get("operating_margin"),
                    tv_data.get("operating_margin"),
                ),
                "profit_margin": _first_not_none(
                    sa_data.get("profit_margin"),
                    tv_data.get("profit_margin"),
                ),
                "ebitda_margin": sa_data.get("ebitda_margin"),
                "fcf_margin": sa_data.get("fcf_margin"),
                # Financials & Balance Sheet
                "revenue_ttm": sa_data.get("revenue_ttm"),
                "gross_profit_ttm": sa_data.get("gross_profit_ttm"),
                "operating_income_ttm": sa_data.get("operating_income_ttm"),
                "net_income_ttm": sa_data.get("net_income_ttm"),
                "ebitda_ttm": sa_data.get("ebitda_ttm"),
                "eps_ttm": sa_data.get("eps_ttm"),
                "total_cash": sa_data.get("total_cash"),
                "total_debt": sa_data.get("total_debt"),
                "net_cash": sa_data.get("net_cash"),
                "book_value_per_share": sa_data.get("book_value_per_share"),
                "operating_cash_flow": sa_data.get("operating_cash_flow"),
                "free_cash_flow": _first_not_none(
                    sa_data.get("free_cash_flow"),
                    tv_data.get("free_cash_flow"),
                ),
                "fcf_per_share": sa_data.get("fcf_per_share"),
                "current_ratio": _first_not_none(
                    sa_data.get("current_ratio"),
                    tv_data.get("current_ratio"),
                ),
                "quick_ratio": _first_not_none(
                    sa_data.get("quick_ratio"),
                    tv_data.get("quick_ratio"),
                ),
                "debt_to_equity": _first_not_none(
                    sa_data.get("debt_to_equity"),
                    tv_data.get("debt_to_equity"),
                ),
                "debt_to_ebitda": sa_data.get("debt_to_ebitda"),
                # Ownership & Short Interest
                "insider_ownership_pct": sa_data.get("insider_ownership_pct"),
                "shares_outstanding": sa_data.get("shares_outstanding"),
                "shares_float": sa_data.get("shares_float"),
                "shares_change_yoy": sa_data.get("shares_change_yoy"),
                "short_interest": sa_data.get("short_interest"),
                "short_pct_float": sa_data.get("short_pct_float"),
                "short_ratio": sa_data.get("short_ratio"),
                # Analyst & Scores
                "analyst_consensus": sa_data.get("analyst_consensus"),
                "analyst_count": sa_data.get("analyst_count"),
                "price_target": sa_data.get("price_target"),
                "price_target_upside": sa_data.get("price_target_upside"),
                "altman_z_score": sa_data.get("altman_z_score"),
                "piotroski_f_score": sa_data.get("piotroski_f_score"),
                # Technicals & Momentum
                "beta": _first_not_none(
                    sa_data.get("beta"),
                    yh_data.get("beta"),
                    tv_data.get("beta"),
                ),
                "rsi_14": _first_not_none(tv_data.get("rsi_14"), sa_data.get("rsi_14")),
                "sma_50": _first_not_none(tv_data.get("sma_50"), sa_data.get("sma_50")),
                "sma_200": _first_not_none(tv_data.get("sma_200"), sa_data.get("sma_200")),
                "perf_1w": tv_data.get("perf_1w"),
                "perf_1m": tv_data.get("perf_1m"),
                "perf_3m": tv_data.get("perf_3m"),
                "perf_6m": tv_data.get("perf_6m"),
                "perf_ytd": tv_data.get("perf_ytd"),
                "perf_1y": _first_not_none(tv_data.get("perf_1y"), sa_data.get("perf_1y")),
                "tv_rating": tv_data.get("tv_rating"),
            }

        return merged
