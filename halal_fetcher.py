"""
SABR Halal Stock Screener - Data Fetcher

Extracts financial data from yfinance and Yahoo Finance search API.
"""

from dataclasses import dataclass, field
from typing import Optional

import requests
import yfinance as yf


@dataclass
class StockData:
    ticker: str
    name: str = ""
    sector: str = ""
    industry: str = ""
    market_cap: Optional[float] = None
    quote_type: str = ""
    total_liabilities: Optional[float] = None
    cash_and_equivalents: Optional[float] = None
    short_term_investments: Optional[float] = None
    total_revenue: Optional[float] = None
    interest_income: Optional[float] = None
    interest_expense: Optional[float] = None
    total_assets: Optional[float] = None
    stockholders_equity: Optional[float] = None
    is_etf: bool = False
    errors: list[str] = field(default_factory=list)


@dataclass
class EtfHolding:
    symbol: str
    name: str
    weight: float  # decimal, e.g., 0.078 = 7.8%


@dataclass
class SearchResult:
    symbol: str
    name: str
    exchange: str
    quote_type: str


def _get_balance_sheet_value(balance_sheet, labels: list[str]) -> Optional[float]:
    """Try multiple row labels to extract a value from a yfinance balance sheet."""
    if balance_sheet is None or balance_sheet.empty:
        return None
    for label in labels:
        if label in balance_sheet.index:
            val = balance_sheet.loc[label].dropna()
            if not val.empty:
                v = val.iloc[0]
                if v is not None and v == v:  # not NaN
                    return float(v)
    return None


def _get_income_value(income_stmt, labels: list[str]) -> Optional[float]:
    """Try multiple row labels to extract a value from a yfinance income statement."""
    if income_stmt is None or income_stmt.empty:
        return None
    for label in labels:
        if label in income_stmt.index:
            val = income_stmt.loc[label].dropna()
            if not val.empty:
                v = val.iloc[0]
                if v is not None and v == v:
                    return float(v)
    return None


def fetch_stock_data(ticker: str) -> StockData:
    """Fetch all relevant financial data for a ticker using yfinance."""
    data = StockData(ticker=ticker.upper())

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
    except Exception as e:
        data.errors.append(f"Failed to fetch ticker info: {e}")
        return data

    # Basic info
    data.name = info.get("longName") or info.get("shortName") or ""
    data.sector = info.get("sector") or ""
    data.industry = info.get("industry") or ""
    data.market_cap = info.get("marketCap")
    data.quote_type = info.get("quoteType") or ""
    data.is_etf = data.quote_type == "ETF"

    # For ETFs, we only need basic info
    if data.is_etf:
        return data

    # Balance sheet values (try multiple label variants for yfinance compatibility)
    try:
        bs = t.balance_sheet
    except Exception:
        bs = None
        data.errors.append("Could not fetch balance sheet")

    data.total_liabilities = _get_balance_sheet_value(bs, [
        "Total Liabilities Net Minority Interest",
        "Total Liab",
        "Total Liabilities",
        "TotalLiabilitiesNetMinorityInterest",
    ])

    data.cash_and_equivalents = _get_balance_sheet_value(bs, [
        "Cash And Cash Equivalents",
        "Cash",
        "Cash & Equivalents",
        "CashAndCashEquivalents",
        "Cash Cash Equivalents And Short Term Investments",
    ])

    data.short_term_investments = _get_balance_sheet_value(bs, [
        "Other Short Term Investments",
        "Short Term Investments",
        "OtherShortTermInvestments",
        "Available For Sale Securities",
    ])

    data.total_assets = _get_balance_sheet_value(bs, [
        "Total Assets",
        "TotalAssets",
    ])

    data.stockholders_equity = _get_balance_sheet_value(bs, [
        "Stockholders Equity",
        "Total Stockholder Equity",
        "StockholdersEquity",
        "Common Stock Equity",
        "Total Equity Gross Minority Interest",
    ])

    # Fallback: derive total liabilities from assets - equity
    if data.total_liabilities is None and data.total_assets and data.stockholders_equity:
        data.total_liabilities = data.total_assets - data.stockholders_equity

    # Income statement values
    try:
        inc = t.income_stmt
    except Exception:
        inc = None
        data.errors.append("Could not fetch income statement")

    data.total_revenue = _get_income_value(inc, [
        "Total Revenue",
        "TotalRevenue",
        "Revenue",
        "Operating Revenue",
    ])

    data.interest_income = _get_income_value(inc, [
        "Interest Income",
        "InterestIncome",
        "Interest Income Non Operating",
        "InterestIncomeNonOperating",
    ])

    data.interest_expense = _get_income_value(inc, [
        "Interest Expense",
        "InterestExpense",
        "Interest Expense Non Operating",
        "InterestExpenseNonOperating",
    ])

    return data


def fetch_etf_holdings(ticker: str) -> list[EtfHolding]:
    """Fetch top holdings for an ETF using yfinance funds_data."""
    try:
        t = yf.Ticker(ticker)
        holdings_df = t.funds_data.top_holdings
        if holdings_df is None or holdings_df.empty:
            return []
    except Exception:
        return []

    holdings = []
    for symbol, row in holdings_df.iterrows():
        name = row.get("Name", "") or ""
        weight = row.get("Holding Percent", 0) or 0
        if isinstance(weight, str):
            weight = float(weight.strip("%")) / 100
        holdings.append(EtfHolding(
            symbol=str(symbol),
            name=str(name),
            weight=float(weight),
        ))
    return holdings


def search_by_name(query: str) -> list[SearchResult]:
    """Search Yahoo Finance for stocks/ETFs matching a name query."""
    url = "https://query2.finance.yahoo.com/v1/finance/search"
    params = {
        "q": query,
        "quotesCount": 10,
        "newsCount": 0,
        "listsCount": 0,
        "enableFuzzyQuery": True,
        "quotesQueryId": "tss_match_phrase_query",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    try:
        resp = requests.get(url, params=params, headers=headers, timeout=10)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return []

    results = []
    for quote in data.get("quotes", []):
        qtype = quote.get("quoteType", "")
        if qtype not in ("EQUITY", "ETF"):
            continue
        results.append(SearchResult(
            symbol=quote.get("symbol", ""),
            name=quote.get("longname") or quote.get("shortname") or "",
            exchange=quote.get("exchDisp") or quote.get("exchange") or "",
            quote_type=qtype,
        ))
    return results
