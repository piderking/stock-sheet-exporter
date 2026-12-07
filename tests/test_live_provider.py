"""Unit tests for pure parsers and merge logic in LiveMarketDataProvider."""

import json

from app.providers.live_provider import (
    _TV_COLUMNS,
    decode_sveltekit_data,
    map_tv_recommend,
    merge_fy2_estimates,
    normalize_institutional_ownership,
    parse_compact_number_str,
    parse_float_str,
    parse_nasdaq_forward_eps_cagr,
    parse_percent_str,
    parse_stockanalysis_forecast,
    parse_stockanalysis_search_results,
    parse_stockanalysis_statistics,
    parse_tradingview_scan,
    parse_wallstreetzen_html,
    parse_yahoo_quote_summary,
    parse_yahoo_search_results,
)


def test_decode_sveltekit_data() -> None:
    arr = [
        {"info": 1, "tags": 4},
        {"name": 2, "price": 3},
        "Apple Inc.",
        355.58,
        [5, 6],
        "tech",
        True,
    ]
    decoded = decode_sveltekit_data(arr)
    assert decoded == {
        "info": {"name": "Apple Inc.", "price": 355.58},
        "tags": ["tech", True],
    }


def test_parse_helpers() -> None:
    assert parse_percent_str("2.94%") == 0.0294
    assert parse_percent_str("+29.18%") == 0.2918
    assert parse_percent_str("-0.42%") == -0.0042
    assert parse_percent_str("n/a") is None
    assert parse_float_str("4.39") == 4.39
    assert parse_float_str("$1,234.50") == 1234.50
    assert parse_float_str("NM") is None

    assert parse_compact_number_str("$5.21T") == 5.21e12
    assert parse_compact_number_str("143.47M") == 143.47e6
    assert parse_compact_number_str("-9.04B") == -9.04e9
    assert parse_compact_number_str("167,000") == 167_000.0
    assert parse_compact_number_str("n/a") is None

    assert map_tv_recommend(0.6) == "Strong Buy"
    assert map_tv_recommend(0.25) == "Buy"
    assert map_tv_recommend(0.0) == "Neutral"
    assert map_tv_recommend(-0.3) == "Sell"
    assert map_tv_recommend(-0.7) == "Strong Sell"
    assert map_tv_recommend(None) is None


def test_parse_stockanalysis_statistics_extended_and_hover() -> None:
    payload = {
        "nodes": [
            {},
            {
                "type": "data",
                "data": [
                    {"info": 1},
                    {"nameFull": 2, "exchange": 3, "type": 4, "quote": 5},
                    "Baidu, Inc.",
                    "NASDAQ",
                    "stocks",
                    {"p": 6, "cp": 7, "h52": 8, "l52": 9, "v": 10},
                    63.49,
                    -0.03,
                    165.30,
                    60.12,
                    2_956_625,
                ],
            },
            {
                "type": "data",
                "data": [
                    {
                        "valuation": 1,
                        "ratios": 2,
                        "financialEfficiency": 3,
                        "shares": 4,
                        "dividends": 5,
                        "scores": 6,
                        "analystForecasts": 7,
                    },
                    {"data": 8},
                    {"data": 9},
                    {"data": 10},
                    {"data": 11},
                    {"data": 12},
                    {"data": 13},
                    {"data": 14},
                    [15],
                    [16, 17],
                    [18, 19],
                    [20],
                    [21],
                    [22],
                    [23, 24],
                    {"id": 25, "value": 26, "hover": 27},
                    {"id": 28, "value": 29},
                    {"id": 30, "value": 31},
                    {"id": 32, "value": 33},
                    {"id": 34, "value": 35},
                    {"id": 36, "value": 37},
                    {"id": 38, "value": 39},
                    {"id": 40, "value": 41},
                    {"id": 42, "value": 43},
                    {"id": 44, "value": 45},
                    "marketcap",
                    "20.96B",
                    "20,962,237,245",
                    "pegRatio",
                    "n/a",
                    "peForward",
                    "15.77",
                    "roe",
                    "2.94%",
                    "employees",
                    "33,500",
                    "sharesInstitutions",
                    "44.51%",
                    "dividendYield",
                    "n/a",
                    "zScore",
                    "2.15",
                    "analystRatings",
                    "Buy",
                    "priceTarget",
                    "$118.09",
                ],
            },
        ]
    }
    parsed = parse_stockanalysis_statistics(payload)
    assert parsed["company_name"] == "Baidu, Inc."
    assert parsed["exchange"] == "NASDAQ"
    assert parsed["price"] == 63.49
    assert round(parsed["change_pct"], 6) == -0.0003
    assert parsed["week_52_high"] == 165.30
    assert parsed["market_cap"] == 20_962_237_245.0
    assert parsed["pe_fwd"] == 15.77
    assert parsed["roe_ttm"] == 0.0294
    assert parsed["employees"] == 33_500
    assert parsed["inst_ownership_pct"] == 0.4451
    assert parsed["altman_z_score"] == 2.15
    assert parsed["analyst_consensus"] == "Buy"
    assert parsed["price_target"] == 118.09
    assert parsed.get("div_yield_fwd") is None
    assert parsed["has_ratios"] is True
    assert parsed["peg_fwd"] is None
    assert parsed["peg_fwd_explicit_na"] is True


def test_parse_yahoo_quote_summary_etf_yield_and_cny_fx_conversion() -> None:
    raw = {
        "assetProfile": {
            "sector": "Communication Services",
            "industry": "Internet Content & Information",
            "fullTimeEmployees": 33500,
        },
        "price": {
            "longName": "Baidu, Inc.",
            "exchange": "NMS",
            "quoteType": "EQUITY",
            "currency": "USD",
            "regularMarketPrice": {"raw": 63.49},
        },
        "summaryDetail": {"dividendYield": {}, "yield": {"raw": 0.0295}},
        "defaultKeyStatistics": {"pegRatio": {"raw": 0.40}, "heldPercentInstitutions": {"raw": 0.21}},
        "financialData": {"financialCurrency": "CNY", "returnOnEquity": {"raw": 0.02938}},
        "majorHoldersBreakdown": {"institutionsPercentHeld": {"raw": 0.2088}},
        "earningsTrend": {
            "trend": [
                {
                    "period": "0q",
                    "endDate": "2026-12-31",
                    "earningsEstimate": {"avg": {"raw": 5.32649}},
                    "revenueEstimate": {"avg": {"raw": 32_339_386_740}},
                },
                {
                    "period": "0y",
                    "endDate": "2026-12-31",
                    "earningsEstimate": {"avg": {"raw": 32.92508}},
                    "revenueEstimate": {"avg": {"raw": 126_822_841_570}},
                },
                {
                    "period": "+1y",
                    "endDate": "2027-12-31",
                    "earningsEstimate": {"avg": {"raw": 39.57789}},
                    "revenueEstimate": {"avg": {"raw": 134_446_031_259}},
                },
            ]
        },
        "earningsHistory": {
            "history": [
                {
                    "quarter": {"fmt": "2026-09-30"},
                    "epsActual": {"raw": 6.78},
                    "epsEstimate": {"raw": 6.16},
                    "surprisePercent": {"raw": 0.1006},
                },
            ]
        },
        "incomeStatementHistoryQuarterly": {
            "incomeStatementHistory": [
                {"endDate": {"fmt": "2026-09-30"}, "totalRevenue": {"raw": 30_807_000_000}},
            ]
        },
    }
    parsed = parse_yahoo_quote_summary(raw, fx_rate=6.6592)
    assert parsed["exchange"] == "NASDAQ"
    assert parsed["sector"] == "Communication Services"
    assert parsed["div_yield_fwd"] == 0.0295
    assert round(parsed["curr_qtr_eps_est"], 2) == 0.80
    assert round(parsed["eps_fy0"], 2) == 4.94
    assert round(parsed["eps_fy1"], 2) == 5.94
    assert round(parsed["rev_fy0"] / 1e9, 2) == 19.04
    assert round(parsed["rev_fy1"] / 1e9, 2) == 20.19
    assert round(parsed["latest_qtr_eps"], 2) == 1.02
    assert round(parsed["latest_qtr_eps_est"], 2) == 0.93
    assert parsed["latest_qtr_surprise_pct"] == 0.1006
    assert round(parsed["latest_qtr_rev"] / 1e9, 2) == 4.63
    assert parsed["latest_qtr_period"] == "2026-09-30"


def test_parse_wallstreetzen_html_and_merge_fy2_estimates() -> None:
    html = (
        '<script>window.__DATA__ = {"forecastedRevenue":'
        + json.dumps(
            [
                {"periodFiscalYear": 2026, "salesMean": "129752.0"},
                {"periodFiscalYear": 2027, "salesMean": "137790.0"},
                {"periodFiscalYear": 2028, "salesMean": "152197.0"},
            ]
        )
        + ',"forecastedEarnings":'
        + json.dumps(
            [
                {"periodFiscalYear": 2026, "earningsPerShareMean": "37.9175"},
                {"periodFiscalYear": 2027, "earningsPerShareMean": "47.2095"},
                {"periodFiscalYear": 2028, "earningsPerShareMean": "56.7538"},
            ]
        )
        + "};</script>"
    )
    wsz = parse_wallstreetzen_html(html)
    assert wsz["eps_by_year"][2028] == 56.7538
    assert wsz["rev_by_year"][2028] == 152_197_000_000.0

    yahoo_bidu = {
        "fy0_year": 2026,
        "fy1_year": 2027,
        "eps_fy0": 4.9443,
        "eps_fy1": 5.9433,
        "rev_fy0": 19_044_756_362.6,
        "rev_fy1": 20_189_516_947.8,
    }
    merged_bidu = merge_fy2_estimates(yahoo_bidu, wsz, fx_rate=6.6592)
    assert round(merged_bidu["eps_fy2"], 2) == 7.14
    assert round(merged_bidu["rev_fy2"] / 1e9, 2) == 22.86


def test_parse_tradingview_scan_extended() -> None:
    aapl_row = [None] * len(_TV_COLUMNS)
    idx = {name: i for i, name in enumerate(_TV_COLUMNS)}
    aapl_row[idx["name"]] = "AAPL"
    aapl_row[idx["sector"]] = "Electronic Technology"
    aapl_row[idx["close"]] = 358.54
    aapl_row[idx["change"]] = 0.83
    aapl_row[idx["price_earnings_growth_ttm"]] = 1.95
    aapl_row[idx["return_on_equity"]] = 142.26
    aapl_row[idx["dividends_yield_current"]] = 0.30
    aapl_row[idx["RSI"]] = 60.20
    aapl_row[idx["Perf.YTD"]] = 31.69
    aapl_row[idx["Recommend.All"]] = 0.60

    jnj_row = [None] * len(_TV_COLUMNS)
    jnj_row[idx["name"]] = "JNJ"
    jnj_row[idx["close"]] = 273.94
    jnj_row[idx["price_earnings_growth_ttm"]] = -1.2
    jnj_row[idx["dividends_yield_current"]] = 0.0

    payload = {
        "data": [
            {"s": "NASDAQ:AAPL", "d": aapl_row},
            {"s": "NYSE:JNJ", "d": jnj_row},
        ]
    }
    parsed = parse_tradingview_scan(payload)
    assert parsed["AAPL"]["peg_ttm"] == 1.95
    assert parsed["AAPL"]["sector"] == "Electronic Technology"
    assert parsed["AAPL"]["rsi_14"] == 60.20
    assert round(parsed["AAPL"]["perf_ytd"], 4) == 0.3169
    assert parsed["AAPL"]["tv_rating"] == "Strong Buy"
    assert round(parsed["AAPL"]["roe_ttm"], 4) == 1.4226
    assert round(parsed["AAPL"]["div_yield_fwd"], 4) == 0.0030
    assert "peg_ttm" not in parsed["JNJ"]
    assert "div_yield_fwd" not in parsed["JNJ"]


def test_parse_search_results() -> None:
    yahoo_payload = {
        "quotes": [
            {"symbol": "APC.DE", "shortname": "Apple Inc.", "quoteType": "EQUITY", "exchDisp": "Frankfurt"},
            {"symbol": "AAPL", "longname": "Apple Inc.", "quoteType": "EQUITY", "exchDisp": "NASDAQ", "typeDisp": "Equity"},
            {"symbol": "BTC-USD", "shortname": "Bitcoin USD", "quoteType": "CRYPTOCURRENCY"},
            {"symbol": "SCHD", "longname": "Schwab U.S. Dividend Equity ETF", "quoteType": "ETF", "exchDisp": "NYSEArca", "typeDisp": "ETF"},
        ]
    }
    y_res = parse_yahoo_search_results(yahoo_payload, limit=5)
    assert [item["symbol"] for item in y_res] == ["AAPL", "SCHD", "APC.DE"]
    assert y_res[0]["name"] == "Apple Inc."
    assert y_res[1]["type"] == "ETF"

    sa_payload = {
        "data": [
            {"id": "AAPL", "s": "AAPL", "t": "s", "n": "Apple Inc."},
            {"id": "TSX-APLE", "s": "tsx/APLE", "t": "sy", "n": "Foreign ETF"},
            {"id": "SCHD", "s": "SCHD", "t": "e", "n": "Schwab U.S. Dividend Equity ETF"},
        ]
    }
    sa_res = parse_stockanalysis_search_results(sa_payload, limit=5)
    assert [item["symbol"] for item in sa_res] == ["AAPL", "SCHD"]
    assert sa_res[1]["type"] == "ETF"


def test_parse_stockanalysis_forecast_and_sp_global_fy2() -> None:
    sa_fc_payload = {
        "nodes": [
            {},
            {},
            {
                "type": "data",
                "data": [
                    {"estimates": 1},
                    {"stats": 2},
                    {"annual": 3},
                    {"epsThis": 4, "epsNext": 5, "revenueThis": 6, "revenueNext": 7},
                    {"last": 8, "this": 9},
                    {"this": 10},
                    {"last": 11, "this": 12},
                    {"this": 13},
                    17.28,
                    20.08,
                    24.26,
                    331_839_000_000.0,
                    395_968_682_130.0,
                    478_476_487_810.0,
                ],
            },
        ]
    }
    sa_fc = parse_stockanalysis_forecast(sa_fc_payload)
    assert sa_fc["sa_eps_last"] == 17.28
    assert sa_fc["sa_eps_fy0"] == 20.08
    assert sa_fc["sa_rev_last"] == 331_839_000_000.0

    # MSFT scenario: WallStreetZen lacks 2029, S&P Global 3Y CAGR fills FY+2 cleanly
    msft_yh = {
        "fy0_year": 2027,
        "fy1_year": 2028,
        "eps_fy0": 20.0841,
        "eps_fy1": 24.2636,
        "rev_fy0": 395_968_682_130.0,
        "rev_fy1": 478_476_487_810.0,
    }
    msft_wsz = {"eps_by_year": {2027: 20.45, 2028: 24.45}, "rev_by_year": {2027: 404e9, 2028: 487e9}}
    msft_stats = {"eps_growth_3y": 0.2046, "rev_growth_3y": 0.2094}
    merged_msft = merge_fy2_estimates(
        msft_yh, msft_wsz, sa_stats=msft_stats, sa_forecast=sa_fc, fx_rate=1.0
    )
    assert round(merged_msft["eps_fy2"], 2) == 30.20
    assert round(merged_msft["rev_fy2"] / 1e9, 2) == 587.00

    # BIDU ADR scenario: S&P Global 3Y revenue CAGR gives USD revenue within 0.2% of Seeking Alpha
    bidu_fc = {
        "sa_eps_last": 55.2216,
        "sa_eps_fy0": 34.2564,
        "sa_rev_last": 129_079_000_000.0,
    }
    bidu_yh = {
        "fy0_year": 2026,
        "fy1_year": 2027,
        "eps_fy0": 4.9492,
        "eps_fy1": 5.7649,
        "rev_fy0": 19_040_799_423.0,
        "rev_fy1": 20_108_561_670.0,
    }
    bidu_stats = {"eps_growth_3y": -0.0562, "rev_growth_3y": 0.0464}
    merged_bidu = merge_fy2_estimates(
        bidu_yh, {"eps_by_year": {}, "rev_by_year": {}}, sa_stats=bidu_stats, sa_forecast=bidu_fc, fx_rate=6.6592
    )
    assert round(merged_bidu["rev_fy2"] / 1e9, 2) == 22.21
    assert merged_bidu["eps_fy2"] is not None


def test_normalize_institutional_ownership_and_nasdaq_cagr() -> None:
    # ON exceeds 100% due to short/13F overlap -> capped cleanly to 1 - insider
    assert normalize_institutional_ownership(1.0524, 0.0032) == 0.9968
    assert normalize_institutional_ownership(1.02, None) == 1.0
    assert normalize_institutional_ownership(0.7618, 0.0887) == 0.7618
    assert normalize_institutional_ownership(None, 0.05) is None

    lly_payload = {
        "data": {
            "yearlyForecast": {
                "rows": [
                    {"fiscalEnd": "Dec 2026", "consensusEPSForecast": 35.73},
                    {"fiscalEnd": "Dec 2027", "consensusEPSForecast": 51.33},
                    {"fiscalEnd": "Dec 2028", "consensusEPSForecast": 58.72},
                    {"fiscalEnd": "Dec 2029", "consensusEPSForecast": 59.82},
                ]
            }
        }
    }
    assert round(parse_nasdaq_forward_eps_cagr(lly_payload) * 100, 2) == 18.74

    tgt_payload = {
        "data": {
            "yearlyForecast": {
                "rows": [
                    {"fiscalEnd": "Jan 2027", "consensusEPSForecast": 8.98},
                    {"fiscalEnd": "Jan 2028", "consensusEPSForecast": 9.69},
                    {"fiscalEnd": "Jan 2029", "consensusEPSForecast": 10.67},
                    {"fiscalEnd": "Jan 2030", "consensusEPSForecast": 11.34},
                ]
            }
        }
    }
    assert round(parse_nasdaq_forward_eps_cagr(tgt_payload) * 100, 2) == 8.09

    crdo_payload = {
        "data": {
            "yearlyForecast": {
                "rows": [
                    {"fiscalEnd": "Apr 2027", "consensusEPSForecast": 4.59},
                    {"fiscalEnd": "Apr 2028", "consensusEPSForecast": 7.70},
                    {"fiscalEnd": "Apr 2029", "consensusEPSForecast": 9.98},
                ]
            }
        }
    }
    assert round(parse_nasdaq_forward_eps_cagr(crdo_payload) * 100, 2) == 47.45

    short_payload = {"data": {"yearlyForecast": {"rows": [{"consensusEPSForecast": 1.0}, {"consensusEPSForecast": 2.0}]}}}
    assert parse_nasdaq_forward_eps_cagr(short_payload) is None
