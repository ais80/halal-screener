"""
SABR Halal Stock Screener - Data Fetcher

Extracts financial data from yfinance, Yahoo Finance search API,
and ETF provider websites (SSGA/SPDR, iShares) for full holdings.
"""

import csv
import io
import logging
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd
import requests
import yfinance as yf

logger = logging.getLogger(__name__)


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


_HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

# ---------------------------------------------------------------------------
# Provider-specific full holdings fetchers
# ---------------------------------------------------------------------------

def _fetch_holdings_ssga(ticker: str) -> list[EtfHolding]:
    """Fetch ALL holdings from SSGA (State Street / SPDR ETFs) via XLSX."""
    url = (
        "https://www.ssga.com/us/en/intermediary/etfs/library-content/"
        f"products/fund-data/etfs/us/holdings-daily-us-en-{ticker.lower()}.xlsx"
    )
    try:
        resp = requests.get(url, headers=_HTTP_HEADERS, timeout=20)
        if resp.status_code != 200:
            return []
    except Exception:
        return []

    try:
        df = pd.read_excel(io.BytesIO(resp.content), engine="openpyxl", header=None)
    except Exception:
        return []

    # Find the header row (contains "Name", "Ticker", "Weight")
    header_idx = None
    for i, row in df.iterrows():
        vals = [str(v).strip().lower() for v in row.values if pd.notna(v)]
        if "name" in vals and "ticker" in vals and "weight" in vals:
            header_idx = i
            break

    if header_idx is None:
        return []

    # Re-read with proper header (case-insensitive column lookup)
    raw_cols = df.iloc[header_idx].values
    df.columns = raw_cols
    df = df.iloc[header_idx + 1:].reset_index(drop=True)

    # Normalize column names: strip whitespace, build case-insensitive map
    col_map = {}
    for c in df.columns:
        if isinstance(c, str):
            col_map[c] = c.strip()
    df.rename(columns=col_map, inplace=True)
    # Map lowercase -> actual column name for case-insensitive access
    col_lower = {str(c).strip().lower(): c for c in df.columns if isinstance(c, str)}
    ticker_col = col_lower.get("ticker", "Ticker")
    name_col = col_lower.get("name", "Name")
    weight_col = col_lower.get("weight", "Weight")

    # Non-equity holdings to skip (cash, derivatives, money market, etc.)
    _SKIP_NAMES = {"us dollar", "money market", "cash collateral", "net other"}

    holdings = []
    for _, row in df.iterrows():
        symbol = str(row.get(ticker_col, "")).strip()
        name = str(row.get(name_col, "")).strip()
        weight_raw = row.get(weight_col, 0)

        if not symbol or symbol == "nan" or symbol == "-":
            continue
        if not name or name == "nan":
            continue

        # Skip cash positions, derivatives, and money market instruments
        name_lower = name.lower()
        if any(skip in name_lower for skip in _SKIP_NAMES):
            continue
        # Skip options/futures (symbols with digits in unusual patterns)
        if not symbol.replace(".", "").replace("-", "").replace("/", "").isalpha():
            continue

        # Weight is in percentage (e.g. 7.31) - convert to decimal
        try:
            weight = float(weight_raw) / 100.0
        except (ValueError, TypeError):
            continue

        if weight <= 0:
            continue

        holdings.append(EtfHolding(symbol=symbol, name=name, weight=weight))

    return holdings


def _fetch_holdings_ishares(ticker: str) -> list[EtfHolding]:
    """Fetch ALL holdings from iShares (BlackRock) via CSV download."""
    # iShares direct CSV download endpoint (no product ID needed)
    url = (
        f"https://www.ishares.com/us/products/etf-product-list/"
        f"1467271812596.ajax?fileType=csv"
        f"&fileName={ticker.upper()}_holdings&dataType=fund"
    )
    try:
        resp = requests.get(url, headers=_HTTP_HEADERS, timeout=20)
        if resp.status_code != 200 or len(resp.content) < 500:
            return []
    except Exception:
        return []

    try:
        text = resp.content.decode("utf-8-sig")
        lines = text.strip().split("\n")
    except Exception:
        return []

    # Find the header row with Ticker, Name, Weight columns
    header_idx = None
    for i, line in enumerate(lines):
        lower = line.lower()
        if "ticker" in lower and "name" in lower and "weight" in lower:
            header_idx = i
            break

    if header_idx is None:
        return []

    # Parse CSV from the header row onward
    reader = csv.DictReader(lines[header_idx:])
    holdings = []
    for row in reader:
        symbol = (row.get("Ticker") or "").strip().strip('"')
        name = (row.get("Name") or "").strip().strip('"')
        weight_str = (row.get("Weight (%)") or row.get("Weight") or "").strip().strip('"')

        if not symbol or symbol == "-" or not name:
            continue

        try:
            weight = float(weight_str) / 100.0
        except (ValueError, TypeError):
            continue

        if weight <= 0:
            continue

        holdings.append(EtfHolding(symbol=symbol, name=name, weight=weight))

    return holdings


# Map international ETFs to US equivalents for full holdings lookup
_INTL_TO_US_EQUIV = {
    "VUSA": "VOO", "VUAG": "VOO",         # Vanguard S&P 500
    "VWRL": "VT", "VWRP": "VT",           # Vanguard All-World
    "VHYL": "VYM",                         # Vanguard High Dividend
    "VFEM": "VWO",                         # Vanguard Emerging Markets
    "VEVE": "VEA",                         # Vanguard Developed Markets
    "VNRT": "VTIP",                        # Vanguard TIPS
    "CSPX": "IVV", "SXR8": "IVV",         # iShares S&P 500
    "SWDA": "URTH", "IWDA": "URTH",       # iShares World
    "EIMI": "EEM",                         # iShares EM
    "IUIT": "IYW",                         # iShares US Tech
}


def _fetch_holdings_vanguard(ticker: str) -> list[EtfHolding]:
    """Fetch ALL holdings from Vanguard US API (works for US Vanguard ETFs)."""
    url = (
        f"https://investor.vanguard.com/investment-products/etfs/"
        f"profile/api/{ticker}/portfolio-holding/stock"
    )
    try:
        resp = requests.get(url, headers=_HTTP_HEADERS, timeout=20)
        if resp.status_code != 200:
            return []
        data = resp.json()
    except Exception:
        return []

    # Check for valid response (has 'fund' key with 'entity' list)
    entities = data.get("fund", {}).get("entity", [])
    if not entities:
        return []

    holdings = []
    for entity in entities:
        symbol = (entity.get("ticker") or "").strip()
        name = entity.get("longName") or entity.get("shortName") or ""
        weight_str = entity.get("percentWeight", "0")

        if not symbol or symbol == "-":
            continue

        try:
            weight = float(weight_str) / 100.0
        except (ValueError, TypeError):
            continue

        if weight <= 0:
            continue

        holdings.append(EtfHolding(symbol=symbol, name=name.strip(), weight=weight))

    return holdings


# ---------------------------------------------------------------------------
# SEC EDGAR NPORT-P universal fetcher (works for ALL US ETFs)
# ---------------------------------------------------------------------------

_EDGAR_HEADERS = {
    "User-Agent": "SabrWealth ETFResearch tool@sabrwealth.com",
    "Accept-Encoding": "gzip, deflate",
}

# Known CIK mappings: ticker -> (cik, series_name_or_None)
# series_name is used for funds that are a series within a trust
_EDGAR_CIK_MAP: dict[str, tuple[str, str | None]] = {
    "QQQ":  ("1067839", None),
    "QQQM": ("1790161", None),
    "HLAL": ("1683471", "Wahed FTSE USA Shariah ETF"),
    "SPUS": ("1683471", "SP Funds S&P 500 Sharia Industry Exclusions ETF"),
    "AMAL": ("1683471", "Wahed Dow Jones Islamic World ETF"),
    "IVV":  ("1423729", None),
    "VTI":  ("1137774", None),
    "VOO":  ("922908",  None),
    "VT":   ("922908",  "Vanguard Total World Stock Index Fund"),
    "ARKK": ("1697855", None),
    "DIA":  ("797983",  None),
    "IWM":  ("1159159", None),
}


def _resolve_ticker_from_name(name: str) -> str:
    """Resolve a company name to a ticker symbol via Yahoo Finance search."""
    url = "https://query2.finance.yahoo.com/v1/finance/search"
    params = {"q": name, "quotesCount": 1, "newsCount": 0, "listsCount": 0}
    try:
        resp = requests.get(url, params=params, headers=_HTTP_HEADERS, timeout=5)
        data = resp.json()
        quotes = data.get("quotes", [])
        if quotes:
            return quotes[0].get("symbol", "")
    except Exception:
        pass
    return ""


def _edgar_search_nport(keyword: str) -> list[dict]:
    """Search SEC EDGAR full-text index for NPORT-P filings matching keyword."""
    url = (
        "https://efts.sec.gov/LATEST/search-index"
        f"?q=%22{requests.utils.quote(keyword)}%22&forms=NPORT-P"
    )
    try:
        resp = requests.get(url, headers=_EDGAR_HEADERS, timeout=20)
        resp.raise_for_status()
        return resp.json().get("hits", {}).get("hits", [])
    except Exception:
        return []


def _edgar_get_filing_xml_url(hit: dict) -> str | None:
    """Given an EDGAR search hit dict, return the primary_doc.xml URL."""
    source = hit.get("_source", {})
    acc = source.get("adsh", "")
    ciks = source.get("ciks", [])
    if not acc or not ciks:
        return None
    cik = ciks[0].lstrip("0")
    acc_nodash = acc.replace("-", "")
    return (
        f"https://www.sec.gov/Archives/edgar/data/{cik}/"
        f"{acc_nodash}/primary_doc.xml"
    )


def _parse_nport_xml(xml_content: bytes) -> list[dict]:
    """Parse SEC EDGAR NPORT-P XML into a list of holdings dicts."""
    root = ET.fromstring(xml_content)
    ns = {"n": "http://www.sec.gov/edgar/nport"}

    rows = []
    for h in root.findall(".//n:invstOrSec", ns):
        name = h.findtext("n:name", namespaces=ns) or ""
        cusip = h.findtext("n:cusip", namespaces=ns) or ""
        pct = h.findtext("n:pctVal", namespaces=ns) or "0"
        asset_cat = h.findtext("n:assetCat", namespaces=ns) or ""

        try:
            weight = float(pct)
        except (ValueError, TypeError):
            weight = 0.0

        if weight <= 0 or not name:
            continue

        rows.append({"name": name, "cusip": cusip, "weight": weight, "asset_cat": asset_cat})

    # Sort by weight descending
    rows.sort(key=lambda r: r["weight"], reverse=True)
    return rows


def _edgar_get_latest_nport(cik: str) -> str | None:
    """Get the XML URL for the latest NPORT-P filing from a CIK's submissions."""
    sub_url = f"https://data.sec.gov/submissions/CIK{cik.zfill(10)}.json"
    resp = requests.get(sub_url, headers=_EDGAR_HEADERS, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    filings = data.get("filings", {}).get("recent", {})
    forms = filings.get("form", [])
    accessions = filings.get("accessionNumber", [])
    for form, acc in zip(forms, accessions):
        if "NPORT" in form.upper():
            acc_nodash = acc.replace("-", "")
            return (
                f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                f"{acc_nodash}/primary_doc.xml"
            )
    return None


def _fetch_holdings_edgar(ticker: str) -> list[EtfHolding]:
    """Fetch ALL holdings from SEC EDGAR NPORT-P (works for any US ETF)."""
    ticker_upper = ticker.upper()
    config = _EDGAR_CIK_MAP.get(ticker_upper)

    xml_url = None

    try:
        if config:
            cik, series_name = config
            if series_name:
                # Fund is a series within a trust — search by series name first
                # (the trust CIK may have multiple funds, most recent NPORT
                # could be for a different fund)
                hits = _edgar_search_nport(series_name)
                # Prefer hits with primary_doc.xml (the actual NPORT-P XML)
                for hit in hits:
                    if "primary_doc.xml" in hit.get("_id", ""):
                        xml_url = _edgar_get_filing_xml_url(hit)
                        break
                # Fall back to any hit's accession
                if not xml_url:
                    for hit in hits:
                        xml_url = _edgar_get_filing_xml_url(hit)
                        if xml_url:
                            break
            if not xml_url and cik:
                # Standalone fund with its own CIK — get latest NPORT
                xml_url = _edgar_get_latest_nport(cik)
        else:
            # Unknown ETF — search EDGAR by ticker name
            hits = _edgar_search_nport(ticker_upper)
            for hit in hits:
                if "primary_doc.xml" in hit.get("_id", ""):
                    xml_url = _edgar_get_filing_xml_url(hit)
                    break
            if not xml_url:
                for hit in hits:
                    xml_url = _edgar_get_filing_xml_url(hit)
                    if xml_url:
                        break

        if not xml_url:
            return []

        logger.info("  EDGAR: fetching %s", xml_url)
        resp = requests.get(xml_url, headers=_EDGAR_HEADERS, timeout=60)
        if resp.status_code != 200:
            return []

        rows = _parse_nport_xml(resp.content)
        if not rows:
            return []

    except Exception as e:
        logger.debug("EDGAR fetch failed for %s: %s", ticker_upper, e)
        return []

    # Resolve company names to ticker symbols via Yahoo Finance search
    logger.info("  EDGAR: resolving %d holdings to ticker symbols...", len(rows))
    holdings = []
    for row in rows:
        # Skip non-equity holdings (debt, derivatives, repos, etc.)
        cat = row.get("asset_cat", "").upper()
        if cat and cat not in ("EC", ""):
            # EC = equity common; blank means unspecified (often equity)
            continue

        name = row["name"]
        weight = row["weight"] / 100.0  # EDGAR pctVal is percentage, convert to decimal

        symbol = _resolve_ticker_from_name(name)
        if not symbol:
            continue

        # Skip international tickers and non-standard symbols
        if "." in symbol and not symbol.endswith(".L"):
            continue

        holdings.append(EtfHolding(symbol=symbol, name=name, weight=weight))
        time.sleep(0.05)  # Small delay between Yahoo searches

    return holdings


def _fetch_holdings_yfinance(ticker: str) -> list[EtfHolding]:
    """Fetch top holdings from yfinance (limited to ~10)."""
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
        weight = float(weight)
        # Sanity check: weight should be in [0, 1]; if >1 it's likely a percentage
        if weight > 1.0:
            weight = weight / 100.0
        if weight <= 0 or weight > 1.0:
            continue
        holdings.append(EtfHolding(
            symbol=str(symbol),
            name=str(name),
            weight=weight,
        ))
    return holdings


def fetch_etf_holdings(ticker: str) -> list[EtfHolding]:
    """Fetch ETF holdings, trying provider APIs for full list, then yfinance.

    Tries in order:
    1. SSGA (State Street / SPDR ETFs) - full holdings via XLSX
    2. iShares (BlackRock) - full holdings via CSV
    3. Vanguard US API - full holdings via JSON
    4. For international tickers: strip suffix and retry, or use US equivalent
    5. SEC EDGAR NPORT-P - full holdings for any US ETF (universal)
    6. yfinance funds_data.top_holdings - top ~10 only (last resort)
    """
    ticker_upper = ticker.upper()

    # Strip exchange suffix for provider lookups (e.g. VUSA.L -> VUSA)
    base_ticker = ticker_upper.split(".")[0] if "." in ticker_upper else ticker_upper

    # Try SSGA first (works for all SPDR ETFs)
    for t in dict.fromkeys([ticker_upper, base_ticker]):
        holdings = _fetch_holdings_ssga(t)
        if holdings:
            logger.info("  Fetched %d holdings from SSGA/SPDR", len(holdings))
            return holdings

    # Try iShares
    for t in dict.fromkeys([ticker_upper, base_ticker]):
        holdings = _fetch_holdings_ishares(t)
        if holdings:
            logger.info("  Fetched %d holdings from iShares", len(holdings))
            return holdings

    # Try Vanguard US API
    for t in dict.fromkeys([ticker_upper, base_ticker]):
        holdings = _fetch_holdings_vanguard(t)
        if holdings:
            logger.info("  Fetched %d holdings from Vanguard", len(holdings))
            return holdings

    # For international ETFs: try US equivalent
    us_equiv = _INTL_TO_US_EQUIV.get(base_ticker)
    if us_equiv and us_equiv != base_ticker:
        logger.info("  Trying US equivalent %s for %s...", us_equiv, ticker_upper)
        for fetcher, name in [
            (_fetch_holdings_ssga, "SSGA"),
            (_fetch_holdings_ishares, "iShares"),
            (_fetch_holdings_vanguard, "Vanguard"),
        ]:
            holdings = fetcher(us_equiv)
            if holdings:
                logger.info("  Fetched %d holdings from %s (via %s)", len(holdings), name, us_equiv)
                return holdings

    # Try SEC EDGAR NPORT-P (universal, works for any US ETF)
    for t in dict.fromkeys([ticker_upper, base_ticker]):
        holdings = _fetch_holdings_edgar(t)
        if holdings:
            logger.info("  Fetched %d holdings from SEC EDGAR", len(holdings))
            return holdings

    # Fallback: yfinance top holdings (~10)
    holdings = _fetch_holdings_yfinance(ticker_upper)
    if holdings:
        logger.info("  Fetched %d holdings from yfinance (top only)", len(holdings))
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
