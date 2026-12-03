"""Column schema, column presets, and API request/response models."""

from typing import Any, Literal

from pydantic import BaseModel, Field

ColumnFormat = Literal[
    "text",
    "currency",
    "percent",
    "number",
    "integer",
    "large_number",
    "large_integer",
    "date",
    "rating",
]

RevenueUnit = Literal["raw", "billions", "short"]


class ColumnSpec(BaseModel):
    """Metadata describing a single spreadsheet column."""

    key: str
    label: str
    group: str
    format: ColumnFormat
    source: str
    default_visible: bool = True
    description: str = ""


class ColumnPreset(BaseModel):
    """Prebuilt named selection of columns."""

    id: str
    name: str
    description: str
    columns: list[str]


COLUMN_DEFINITIONS: list[ColumnSpec] = [
    # --- Core 17 (default visible) ---
    ColumnSpec(
        key="symbol",
        label="Symbol",
        group="Overview",
        format="text",
        source="shared",
        description="Ticker symbol",
    ),
    ColumnSpec(
        key="company_name",
        label="Company",
        group="Overview",
        format="text",
        source="shared",
        description="Company or fund name",
    ),
    ColumnSpec(
        key="price",
        label="Price",
        group="Price & Range",
        format="currency",
        source="stockanalysis",
        description="Current or last close stock price",
    ),
    ColumnSpec(
        key="div_yield_fwd",
        label="Yield (FWD)",
        group="Dividends & Yield",
        format="percent",
        source="stockanalysis",
        description="Forward dividend yield",
    ),
    ColumnSpec(
        key="eps_fy0",
        label="EPS Est (FY0)",
        group="Earnings & Revenue Estimates",
        format="number",
        source="yahoo",
        description="Current fiscal year consensus EPS estimate",
    ),
    ColumnSpec(
        key="eps_fy1",
        label="EPS Est (FY+1)",
        group="Earnings & Revenue Estimates",
        format="number",
        source="yahoo",
        description="Next fiscal year consensus EPS estimate",
    ),
    ColumnSpec(
        key="eps_fy2",
        label="EPS Est (FY+2)",
        group="Earnings & Revenue Estimates",
        format="number",
        source="wallstreetzen",
        description="Two years forward consensus EPS estimate",
    ),
    ColumnSpec(
        key="rev_fy0",
        label="Rev Est (FY0)",
        group="Earnings & Revenue Estimates",
        format="large_number",
        source="yahoo",
        description="Current fiscal year consensus revenue estimate",
    ),
    ColumnSpec(
        key="rev_fy1",
        label="Rev Est (FY+1)",
        group="Earnings & Revenue Estimates",
        format="large_number",
        source="yahoo",
        description="Next fiscal year consensus revenue estimate",
    ),
    ColumnSpec(
        key="rev_fy2",
        label="Rev Est (FY+2)",
        group="Earnings & Revenue Estimates",
        format="large_number",
        source="wallstreetzen",
        description="Two years forward consensus revenue estimate",
    ),
    ColumnSpec(
        key="roe_ttm",
        label="ROE (TTM)",
        group="Profitability & Margins",
        format="percent",
        source="stockanalysis",
        description="Return on Equity (TTM)",
    ),
    ColumnSpec(
        key="inst_ownership_pct",
        label="Inst. Ownership %",
        group="Ownership & Short Interest",
        format="percent",
        source="stockanalysis",
        description="Institutional ownership percentage of shares outstanding",
    ),
    ColumnSpec(
        key="peg_ttm",
        label="PEG (TTM)",
        group="Valuation",
        format="number",
        source="tradingview",
        description="Price/Earnings-to-Growth ratio (TTM)",
    ),
    ColumnSpec(
        key="peg_fwd",
        label="PEG (FWD)",
        group="Valuation",
        format="number",
        source="stockanalysis",
        description="Forward Price/Earnings-to-Growth ratio",
    ),
    ColumnSpec(
        key="latest_qtr_eps",
        label="Latest Qtr EPS",
        group="Latest Quarter",
        format="number",
        source="yahoo",
        description="Most recent reported quarter actual EPS",
    ),
    ColumnSpec(
        key="latest_qtr_rev",
        label="Latest Qtr Rev",
        group="Latest Quarter",
        format="large_number",
        source="yahoo",
        description="Most recent reported quarter total revenue",
    ),
    ColumnSpec(
        key="latest_qtr_period",
        label="Latest Qtr",
        group="Latest Quarter",
        format="text",
        source="yahoo",
        description="Most recent reported quarter end date",
    ),
    # --- Overview (extended) ---
    ColumnSpec(
        key="exchange",
        label="Exchange",
        group="Overview",
        format="text",
        source="shared",
        default_visible=False,
        description="Primary listing exchange (NASDAQ, NYSE, etc.)",
    ),
    ColumnSpec(
        key="sector",
        label="Sector",
        group="Overview",
        format="text",
        source="yahoo",
        default_visible=False,
        description="Company market sector",
    ),
    ColumnSpec(
        key="industry",
        label="Industry",
        group="Overview",
        format="text",
        source="yahoo",
        default_visible=False,
        description="Company industry classification",
    ),
    ColumnSpec(
        key="employees",
        label="Employees",
        group="Overview",
        format="large_integer",
        source="stockanalysis",
        default_visible=False,
        description="Full-time employee headcount",
    ),
    # --- Price & Range (extended) ---
    ColumnSpec(
        key="change_pct",
        label="Day Change %",
        group="Price & Range",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Latest trading day percent change",
    ),
    ColumnSpec(
        key="week_52_high",
        label="52W High",
        group="Price & Range",
        format="currency",
        source="stockanalysis",
        default_visible=False,
        description="52-week high share price",
    ),
    ColumnSpec(
        key="week_52_low",
        label="52W Low",
        group="Price & Range",
        format="currency",
        source="stockanalysis",
        default_visible=False,
        description="52-week low share price",
    ),
    ColumnSpec(
        key="market_cap",
        label="Market Cap",
        group="Price & Range",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Total market capitalization",
    ),
    ColumnSpec(
        key="enterprise_value",
        label="Enterprise Value",
        group="Price & Range",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Enterprise value (market cap + debt - cash)",
    ),
    ColumnSpec(
        key="volume",
        label="Volume",
        group="Price & Range",
        format="large_integer",
        source="stockanalysis",
        default_visible=False,
        description="Latest trading session share volume",
    ),
    ColumnSpec(
        key="avg_volume",
        label="Avg Volume",
        group="Price & Range",
        format="large_integer",
        source="stockanalysis",
        default_visible=False,
        description="Average daily trading volume",
    ),
    # --- Earnings & Revenue Estimates (extended) ---
    ColumnSpec(
        key="eps_growth_3y",
        label="3Y EPS Growth Est",
        group="Earnings & Revenue Estimates",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="3-year projected annual EPS growth rate",
    ),
    ColumnSpec(
        key="rev_growth_3y",
        label="3Y Rev Growth Est",
        group="Earnings & Revenue Estimates",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="3-year projected annual revenue growth rate",
    ),
    ColumnSpec(
        key="curr_qtr_eps_est",
        label="Curr Qtr EPS Est",
        group="Earnings & Revenue Estimates",
        format="number",
        source="yahoo",
        default_visible=False,
        description="Current quarter consensus EPS estimate",
    ),
    ColumnSpec(
        key="curr_qtr_rev_est",
        label="Curr Qtr Rev Est",
        group="Earnings & Revenue Estimates",
        format="large_number",
        source="yahoo",
        default_visible=False,
        description="Current quarter consensus revenue estimate",
    ),
    ColumnSpec(
        key="earnings_date",
        label="Earnings Date",
        group="Earnings & Revenue Estimates",
        format="date",
        source="stockanalysis",
        default_visible=False,
        description="Most recent or upcoming earnings release date",
    ),
    # --- Latest Quarter (extended) ---
    ColumnSpec(
        key="latest_qtr_eps_est",
        label="Latest Qtr EPS Est",
        group="Latest Quarter",
        format="number",
        source="yahoo",
        default_visible=False,
        description="Consensus EPS estimate for the most recent reported quarter",
    ),
    ColumnSpec(
        key="latest_qtr_surprise_pct",
        label="Latest Qtr Surprise %",
        group="Latest Quarter",
        format="percent",
        source="yahoo",
        default_visible=False,
        description="EPS beat/miss percentage for the most recent reported quarter",
    ),
    # --- Dividends & Yield (extended) ---
    ColumnSpec(
        key="div_rate_annual",
        label="Div Rate (Annual)",
        group="Dividends & Yield",
        format="currency",
        source="stockanalysis",
        default_visible=False,
        description="Annualized dividend per share",
    ),
    ColumnSpec(
        key="payout_ratio",
        label="Payout Ratio",
        group="Dividends & Yield",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Dividend payout ratio of earnings",
    ),
    ColumnSpec(
        key="div_growth_yoy",
        label="Div Growth (YoY)",
        group="Dividends & Yield",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Year-over-year dividend growth rate",
    ),
    ColumnSpec(
        key="div_growth_years",
        label="Div Growth Years",
        group="Dividends & Yield",
        format="integer",
        source="stockanalysis",
        default_visible=False,
        description="Consecutive years of dividend growth",
    ),
    ColumnSpec(
        key="buyback_yield",
        label="Buyback Yield",
        group="Dividends & Yield",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Net share buyback yield",
    ),
    ColumnSpec(
        key="shareholder_yield",
        label="Shareholder Yield",
        group="Dividends & Yield",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Combined dividend and buyback yield",
    ),
    ColumnSpec(
        key="ex_div_date",
        label="Ex-Div Date",
        group="Dividends & Yield",
        format="date",
        source="stockanalysis",
        default_visible=False,
        description="Most recent ex-dividend date",
    ),
    # --- Valuation (extended) ---
    ColumnSpec(
        key="pe_ttm",
        label="P/E (TTM)",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month Price/Earnings ratio",
    ),
    ColumnSpec(
        key="pe_fwd",
        label="P/E (FWD)",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Forward Price/Earnings ratio",
    ),
    ColumnSpec(
        key="ps_ttm",
        label="P/S (TTM)",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month Price/Sales ratio",
    ),
    ColumnSpec(
        key="ps_fwd",
        label="P/S (FWD)",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Forward Price/Sales ratio",
    ),
    ColumnSpec(
        key="pb_ratio",
        label="Price / Book",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Price to Book value ratio",
    ),
    ColumnSpec(
        key="p_fcf",
        label="Price / FCF",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Price to Free Cash Flow ratio",
    ),
    ColumnSpec(
        key="ev_sales",
        label="EV / Sales",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Enterprise Value to Sales ratio",
    ),
    ColumnSpec(
        key="ev_ebitda",
        label="EV / EBITDA",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Enterprise Value to EBITDA ratio",
    ),
    ColumnSpec(
        key="ev_ebit",
        label="EV / EBIT",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Enterprise Value to EBIT ratio",
    ),
    ColumnSpec(
        key="ev_fcf",
        label="EV / FCF",
        group="Valuation",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Enterprise Value to Free Cash Flow ratio",
    ),
    ColumnSpec(
        key="earnings_yield",
        label="Earnings Yield",
        group="Valuation",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Inverse of P/E ratio (TTM earnings / price)",
    ),
    ColumnSpec(
        key="fcf_yield",
        label="FCF Yield",
        group="Valuation",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Free Cash Flow yield (FCF / market cap)",
    ),
    # --- Profitability & Margins (extended) ---
    ColumnSpec(
        key="roa_ttm",
        label="ROA (TTM)",
        group="Profitability & Margins",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Return on Assets (TTM)",
    ),
    ColumnSpec(
        key="roic_ttm",
        label="ROIC (TTM)",
        group="Profitability & Margins",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Return on Invested Capital (TTM)",
    ),
    ColumnSpec(
        key="gross_margin",
        label="Gross Margin",
        group="Profitability & Margins",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Gross profit margin (TTM)",
    ),
    ColumnSpec(
        key="operating_margin",
        label="Operating Margin",
        group="Profitability & Margins",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Operating income margin (TTM)",
    ),
    ColumnSpec(
        key="profit_margin",
        label="Net Profit Margin",
        group="Profitability & Margins",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Net profit margin (TTM)",
    ),
    ColumnSpec(
        key="ebitda_margin",
        label="EBITDA Margin",
        group="Profitability & Margins",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="EBITDA margin (TTM)",
    ),
    ColumnSpec(
        key="fcf_margin",
        label="FCF Margin",
        group="Profitability & Margins",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Free Cash Flow margin (TTM)",
    ),
    # --- Financials & Balance Sheet ---
    ColumnSpec(
        key="revenue_ttm",
        label="Revenue (TTM)",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month total revenue",
    ),
    ColumnSpec(
        key="gross_profit_ttm",
        label="Gross Profit (TTM)",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month gross profit",
    ),
    ColumnSpec(
        key="operating_income_ttm",
        label="Operating Inc (TTM)",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month operating income",
    ),
    ColumnSpec(
        key="net_income_ttm",
        label="Net Income (TTM)",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month net income",
    ),
    ColumnSpec(
        key="ebitda_ttm",
        label="EBITDA (TTM)",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month EBITDA",
    ),
    ColumnSpec(
        key="eps_ttm",
        label="EPS (TTM)",
        group="Financials & Balance Sheet",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month diluted EPS",
    ),
    ColumnSpec(
        key="total_cash",
        label="Total Cash",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Cash and short-term investments",
    ),
    ColumnSpec(
        key="total_debt",
        label="Total Debt",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Total short-term and long-term debt",
    ),
    ColumnSpec(
        key="net_cash",
        label="Net Cash",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Cash minus total debt",
    ),
    ColumnSpec(
        key="book_value_per_share",
        label="Book Value / Share",
        group="Financials & Balance Sheet",
        format="currency",
        source="stockanalysis",
        default_visible=False,
        description="Shareholders' equity per share",
    ),
    ColumnSpec(
        key="operating_cash_flow",
        label="Operating Cash Flow",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month cash from operations",
    ),
    ColumnSpec(
        key="free_cash_flow",
        label="Free Cash Flow",
        group="Financials & Balance Sheet",
        format="large_number",
        source="stockanalysis",
        default_visible=False,
        description="Trailing 12-month free cash flow",
    ),
    ColumnSpec(
        key="fcf_per_share",
        label="FCF / Share",
        group="Financials & Balance Sheet",
        format="currency",
        source="stockanalysis",
        default_visible=False,
        description="Free cash flow per share",
    ),
    ColumnSpec(
        key="current_ratio",
        label="Current Ratio",
        group="Financials & Balance Sheet",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Current assets divided by current liabilities",
    ),
    ColumnSpec(
        key="quick_ratio",
        label="Quick Ratio",
        group="Financials & Balance Sheet",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Quick assets divided by current liabilities",
    ),
    ColumnSpec(
        key="debt_to_equity",
        label="Debt / Equity",
        group="Financials & Balance Sheet",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Total debt divided by shareholders' equity",
    ),
    ColumnSpec(
        key="debt_to_ebitda",
        label="Debt / EBITDA",
        group="Financials & Balance Sheet",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Total debt divided by EBITDA",
    ),
    # --- Ownership & Short Interest (extended) ---
    ColumnSpec(
        key="insider_ownership_pct",
        label="Insider Ownership %",
        group="Ownership & Short Interest",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Insider ownership percentage of shares outstanding",
    ),
    ColumnSpec(
        key="shares_outstanding",
        label="Shares Outstanding",
        group="Ownership & Short Interest",
        format="large_integer",
        source="stockanalysis",
        default_visible=False,
        description="Total diluted shares outstanding",
    ),
    ColumnSpec(
        key="shares_float",
        label="Shares Float",
        group="Ownership & Short Interest",
        format="large_integer",
        source="stockanalysis",
        default_visible=False,
        description="Publicly tradable share float",
    ),
    ColumnSpec(
        key="shares_change_yoy",
        label="Shares Change (YoY)",
        group="Ownership & Short Interest",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Year-over-year change in share count",
    ),
    ColumnSpec(
        key="short_interest",
        label="Short Interest",
        group="Ownership & Short Interest",
        format="large_integer",
        source="stockanalysis",
        default_visible=False,
        description="Total shares currently sold short",
    ),
    ColumnSpec(
        key="short_pct_float",
        label="Short % of Float",
        group="Ownership & Short Interest",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Short interest as a percentage of float",
    ),
    ColumnSpec(
        key="short_ratio",
        label="Short Ratio (Days)",
        group="Ownership & Short Interest",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Days to cover short interest",
    ),
    # --- Analyst & Scores ---
    ColumnSpec(
        key="analyst_consensus",
        label="Analyst Rating",
        group="Analyst & Scores",
        format="rating",
        source="stockanalysis",
        default_visible=False,
        description="Wall Street consensus analyst rating",
    ),
    ColumnSpec(
        key="analyst_count",
        label="Analyst Count",
        group="Analyst & Scores",
        format="integer",
        source="stockanalysis",
        default_visible=False,
        description="Number of covering Wall Street analysts",
    ),
    ColumnSpec(
        key="price_target",
        label="Price Target",
        group="Analyst & Scores",
        format="currency",
        source="stockanalysis",
        default_visible=False,
        description="Mean analyst 12-month price target",
    ),
    ColumnSpec(
        key="price_target_upside",
        label="Target Upside %",
        group="Analyst & Scores",
        format="percent",
        source="stockanalysis",
        default_visible=False,
        description="Implied upside/downside to mean price target",
    ),
    ColumnSpec(
        key="altman_z_score",
        label="Altman Z-Score",
        group="Analyst & Scores",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="Financial distress composite score (>3 safe)",
    ),
    ColumnSpec(
        key="piotroski_f_score",
        label="Piotroski F-Score",
        group="Analyst & Scores",
        format="integer",
        source="stockanalysis",
        default_visible=False,
        description="Financial strength score from 0 to 9",
    ),
    # --- Technicals & Momentum ---
    ColumnSpec(
        key="beta",
        label="Beta",
        group="Technicals & Momentum",
        format="number",
        source="stockanalysis",
        default_visible=False,
        description="5-year stock beta vs market",
    ),
    ColumnSpec(
        key="rsi_14",
        label="RSI (14)",
        group="Technicals & Momentum",
        format="number",
        source="tradingview",
        default_visible=False,
        description="14-day Relative Strength Index",
    ),
    ColumnSpec(
        key="sma_50",
        label="SMA 50",
        group="Technicals & Momentum",
        format="currency",
        source="tradingview",
        default_visible=False,
        description="50-day Simple Moving Average",
    ),
    ColumnSpec(
        key="sma_200",
        label="SMA 200",
        group="Technicals & Momentum",
        format="currency",
        source="tradingview",
        default_visible=False,
        description="200-day Simple Moving Average",
    ),
    ColumnSpec(
        key="perf_1w",
        label="Perf 1W",
        group="Technicals & Momentum",
        format="percent",
        source="tradingview",
        default_visible=False,
        description="1-week price performance",
    ),
    ColumnSpec(
        key="perf_1m",
        label="Perf 1M",
        group="Technicals & Momentum",
        format="percent",
        source="tradingview",
        default_visible=False,
        description="1-month price performance",
    ),
    ColumnSpec(
        key="perf_3m",
        label="Perf 3M",
        group="Technicals & Momentum",
        format="percent",
        source="tradingview",
        default_visible=False,
        description="3-month price performance",
    ),
    ColumnSpec(
        key="perf_6m",
        label="Perf 6M",
        group="Technicals & Momentum",
        format="percent",
        source="tradingview",
        default_visible=False,
        description="6-month price performance",
    ),
    ColumnSpec(
        key="perf_ytd",
        label="Perf YTD",
        group="Technicals & Momentum",
        format="percent",
        source="tradingview",
        default_visible=False,
        description="Year-to-date price performance",
    ),
    ColumnSpec(
        key="perf_1y",
        label="Perf 1Y",
        group="Technicals & Momentum",
        format="percent",
        source="tradingview",
        default_visible=False,
        description="1-year price performance",
    ),
    ColumnSpec(
        key="tv_rating",
        label="TV Tech Rating",
        group="Technicals & Momentum",
        format="rating",
        source="tradingview",
        default_visible=False,
        description="TradingView composite technical signal",
    ),
]


COLUMN_PRESETS: list[ColumnPreset] = [
    ColumnPreset(
        id="dad-collection",
        name="Dad Collection",
        description="Core 17 fundamental, estimate, valuation, and quarterly metrics",
        columns=[col.key for col in COLUMN_DEFINITIONS if col.default_visible],
    ),
    ColumnPreset(
        id="valuation",
        name="Valuation",
        description="Multiples, PEG, enterprise value ratios, and cash flow yields",
        columns=[
            "symbol",
            "company_name",
            "price",
            "market_cap",
            "enterprise_value",
            "pe_ttm",
            "pe_fwd",
            "peg_ttm",
            "peg_fwd",
            "ps_ttm",
            "ps_fwd",
            "pb_ratio",
            "p_fcf",
            "ev_sales",
            "ev_ebitda",
            "ev_ebit",
            "ev_fcf",
            "earnings_yield",
            "fcf_yield",
        ],
    ),
    ColumnPreset(
        id="dividends",
        name="Dividends & Income",
        description="Dividend yield, payout safety, buybacks, and total shareholder yield",
        columns=[
            "symbol",
            "company_name",
            "price",
            "div_yield_fwd",
            "div_rate_annual",
            "payout_ratio",
            "div_growth_yoy",
            "div_growth_years",
            "buyback_yield",
            "shareholder_yield",
            "ex_div_date",
            "fcf_margin",
            "debt_to_equity",
        ],
    ),
    ColumnPreset(
        id="growth",
        name="Growth & Estimates",
        description="Multi-year EPS & revenue consensus plus latest quarter surprise",
        columns=[
            "symbol",
            "company_name",
            "price",
            "eps_fy0",
            "eps_fy1",
            "eps_fy2",
            "eps_growth_3y",
            "rev_fy0",
            "rev_fy1",
            "rev_fy2",
            "rev_growth_3y",
            "curr_qtr_eps_est",
            "curr_qtr_rev_est",
            "latest_qtr_eps",
            "latest_qtr_eps_est",
            "latest_qtr_surprise_pct",
            "latest_qtr_rev",
            "latest_qtr_period",
            "earnings_date",
        ],
    ),
    ColumnPreset(
        id="financials",
        name="Financials & Quality",
        description="Income statement, margins, returns, balance sheet, and health scores",
        columns=[
            "symbol",
            "company_name",
            "price",
            "revenue_ttm",
            "gross_profit_ttm",
            "operating_income_ttm",
            "net_income_ttm",
            "ebitda_ttm",
            "eps_ttm",
            "gross_margin",
            "operating_margin",
            "profit_margin",
            "ebitda_margin",
            "fcf_margin",
            "roe_ttm",
            "roa_ttm",
            "roic_ttm",
            "total_cash",
            "total_debt",
            "net_cash",
            "operating_cash_flow",
            "free_cash_flow",
            "current_ratio",
            "debt_to_equity",
            "altman_z_score",
            "piotroski_f_score",
        ],
    ),
    ColumnPreset(
        id="ownership",
        name="Ownership & Short",
        description="Institutional/insider ownership, share float, and short interest",
        columns=[
            "symbol",
            "company_name",
            "price",
            "market_cap",
            "inst_ownership_pct",
            "insider_ownership_pct",
            "shares_outstanding",
            "shares_float",
            "shares_change_yoy",
            "short_interest",
            "short_pct_float",
            "short_ratio",
        ],
    ),
    ColumnPreset(
        id="technicals",
        name="Technicals & Momentum",
        description="Moving averages, RSI, price performance windows, and analyst targets",
        columns=[
            "symbol",
            "company_name",
            "price",
            "change_pct",
            "week_52_high",
            "week_52_low",
            "volume",
            "avg_volume",
            "beta",
            "rsi_14",
            "sma_50",
            "sma_200",
            "perf_1w",
            "perf_1m",
            "perf_3m",
            "perf_6m",
            "perf_ytd",
            "perf_1y",
            "tv_rating",
            "analyst_consensus",
            "price_target",
            "price_target_upside",
        ],
    ),
    ColumnPreset(
        id="all",
        name=f"All Columns ({len(COLUMN_DEFINITIONS)})",
        description="Every available financial, estimate, ownership, and technical metric",
        columns=[col.key for col in COLUMN_DEFINITIONS],
    ),
]


def get_columns(selected_keys: list[str] | None = None) -> list[ColumnSpec]:
    """Return column definitions filtered to valid selected keys in registry order."""
    if not selected_keys:
        return list(COLUMN_DEFINITIONS)
    selected_set = set(selected_keys)
    return [col for col in COLUMN_DEFINITIONS if col.key in selected_set]


class DataRequest(BaseModel):
    """Payload for fetching symbol rows."""

    symbols: list[str] = Field(default_factory=list)
    symbols_text: str | None = None
    columns: list[str] | None = None
    force_refresh: bool = False


class ExportRequest(DataRequest):
    """Payload for exporting symbol rows as TSV or CSV."""

    include_headers: bool = True
    revenue_unit: RevenueUnit = "raw"


class SymbolRow(BaseModel):
    """Single row of data (or error state) for one symbol."""

    symbol: str
    ok: bool = True
    error: str | None = None
    values: dict[str, Any] = Field(default_factory=dict)


class DataResponse(BaseModel):
    """Structured table response returned by /api/data."""

    demo_mode: bool
    provider: str
    fetched_at: str
    columns: list[ColumnSpec]
    rows: list[SymbolRow]
    invalid_symbols: list[str] = Field(default_factory=list)


class SchemaResponse(BaseModel):
    """Available columns, built-in column presets, and active provider metadata."""

    demo_mode: bool
    provider: str
    columns: list[ColumnSpec]
    presets: list[ColumnPreset]


class HealthResponse(BaseModel):
    """Health check response for Railway and local monitoring."""

    status: str
    provider: str
    demo_mode: bool
    version: str


class SymbolSuggestion(BaseModel):
    """Single stock or ETF autocomplete suggestion."""

    symbol: str
    name: str
    exchange: str = ""
    type: str = ""


class SearchResponse(BaseModel):
    """Autocomplete search results returned by /api/search."""

    query: str
    results: list[SymbolSuggestion] = Field(default_factory=list)
