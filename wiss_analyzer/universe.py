"""
WISS - Stock Universe Management

Fetches S&P 500 constituents from Wikipedia with GICS sector mapping.
Falls back to a hard-coded list when offline.
"""

import logging

import pandas as pd

from . import config
from .cache_manager import CacheManager

logger = logging.getLogger(__name__)

_cache = CacheManager()

# ---------------------------------------------------------------------------
# Hard-coded fallback: top stocks per GICS sector (trimmed for size)
# ---------------------------------------------------------------------------
_FALLBACK_STOCKS = [
    # Communication Services
    ("GOOGL", "Alphabet Inc.", "Communication Services"),
    ("META", "Meta Platforms", "Communication Services"),
    ("NFLX", "Netflix Inc.", "Communication Services"),
    ("DIS", "Walt Disney Co.", "Communication Services"),
    ("CMCSA", "Comcast Corp.", "Communication Services"),
    ("T", "AT&T Inc.", "Communication Services"),
    ("VZ", "Verizon Communications", "Communication Services"),
    ("TMUS", "T-Mobile US", "Communication Services"),
    # Consumer Discretionary
    ("AMZN", "Amazon.com Inc.", "Consumer Discretionary"),
    ("TSLA", "Tesla Inc.", "Consumer Discretionary"),
    ("HD", "Home Depot Inc.", "Consumer Discretionary"),
    ("MCD", "McDonald's Corp.", "Consumer Discretionary"),
    ("NKE", "Nike Inc.", "Consumer Discretionary"),
    ("LOW", "Lowe's Companies", "Consumer Discretionary"),
    ("SBUX", "Starbucks Corp.", "Consumer Discretionary"),
    ("TJX", "TJX Companies", "Consumer Discretionary"),
    ("BKNG", "Booking Holdings", "Consumer Discretionary"),
    ("CMG", "Chipotle Mexican Grill", "Consumer Discretionary"),
    # Consumer Staples
    ("PG", "Procter & Gamble", "Consumer Staples"),
    ("KO", "Coca-Cola Co.", "Consumer Staples"),
    ("PEP", "PepsiCo Inc.", "Consumer Staples"),
    ("COST", "Costco Wholesale", "Consumer Staples"),
    ("WMT", "Walmart Inc.", "Consumer Staples"),
    ("PM", "Philip Morris Intl.", "Consumer Staples"),
    ("CL", "Colgate-Palmolive", "Consumer Staples"),
    ("MDLZ", "Mondelez Intl.", "Consumer Staples"),
    # Energy
    ("XOM", "Exxon Mobil Corp.", "Energy"),
    ("CVX", "Chevron Corp.", "Energy"),
    ("COP", "ConocoPhillips", "Energy"),
    ("SLB", "Schlumberger Ltd.", "Energy"),
    ("EOG", "EOG Resources", "Energy"),
    ("MPC", "Marathon Petroleum", "Energy"),
    ("PSX", "Phillips 66", "Energy"),
    ("VLO", "Valero Energy", "Energy"),
    # Financials
    ("BRK-B", "Berkshire Hathaway", "Financials"),
    ("JPM", "JPMorgan Chase", "Financials"),
    ("V", "Visa Inc.", "Financials"),
    ("MA", "Mastercard Inc.", "Financials"),
    ("BAC", "Bank of America", "Financials"),
    ("WFC", "Wells Fargo & Co.", "Financials"),
    ("GS", "Goldman Sachs Group", "Financials"),
    ("MS", "Morgan Stanley", "Financials"),
    ("AXP", "American Express", "Financials"),
    ("BLK", "BlackRock Inc.", "Financials"),
    # Health Care
    ("UNH", "UnitedHealth Group", "Health Care"),
    ("JNJ", "Johnson & Johnson", "Health Care"),
    ("LLY", "Eli Lilly & Co.", "Health Care"),
    ("PFE", "Pfizer Inc.", "Health Care"),
    ("ABBV", "AbbVie Inc.", "Health Care"),
    ("MRK", "Merck & Co.", "Health Care"),
    ("TMO", "Thermo Fisher Scientific", "Health Care"),
    ("ABT", "Abbott Laboratories", "Health Care"),
    ("DHR", "Danaher Corp.", "Health Care"),
    ("BMY", "Bristol-Myers Squibb", "Health Care"),
    # Industrials
    ("CAT", "Caterpillar Inc.", "Industrials"),
    ("UNP", "Union Pacific Corp.", "Industrials"),
    ("HON", "Honeywell Intl.", "Industrials"),
    ("RTX", "RTX Corp.", "Industrials"),
    ("UPS", "United Parcel Service", "Industrials"),
    ("BA", "Boeing Co.", "Industrials"),
    ("DE", "Deere & Company", "Industrials"),
    ("GE", "GE Aerospace", "Industrials"),
    ("LMT", "Lockheed Martin", "Industrials"),
    ("MMM", "3M Company", "Industrials"),
    # Information Technology
    ("AAPL", "Apple Inc.", "Information Technology"),
    ("MSFT", "Microsoft Corp.", "Information Technology"),
    ("NVDA", "NVIDIA Corp.", "Information Technology"),
    ("AVGO", "Broadcom Inc.", "Information Technology"),
    ("CRM", "Salesforce Inc.", "Information Technology"),
    ("ORCL", "Oracle Corp.", "Information Technology"),
    ("CSCO", "Cisco Systems", "Information Technology"),
    ("ACN", "Accenture plc", "Information Technology"),
    ("AMD", "Advanced Micro Devices", "Information Technology"),
    ("ADBE", "Adobe Inc.", "Information Technology"),
    ("INTC", "Intel Corp.", "Information Technology"),
    ("IBM", "IBM Corp.", "Information Technology"),
    ("TXN", "Texas Instruments", "Information Technology"),
    ("QCOM", "Qualcomm Inc.", "Information Technology"),
    # Materials
    ("LIN", "Linde plc", "Materials"),
    ("APD", "Air Products & Chemicals", "Materials"),
    ("SHW", "Sherwin-Williams", "Materials"),
    ("ECL", "Ecolab Inc.", "Materials"),
    ("NEM", "Newmont Corp.", "Materials"),
    ("FCX", "Freeport-McMoRan", "Materials"),
    ("DOW", "Dow Inc.", "Materials"),
    ("NUE", "Nucor Corp.", "Materials"),
    # Real Estate
    ("PLD", "Prologis Inc.", "Real Estate"),
    ("AMT", "American Tower", "Real Estate"),
    ("CCI", "Crown Castle", "Real Estate"),
    ("EQIX", "Equinix Inc.", "Real Estate"),
    ("SPG", "Simon Property Group", "Real Estate"),
    ("O", "Realty Income Corp.", "Real Estate"),
    ("PSA", "Public Storage", "Real Estate"),
    # Utilities
    ("NEE", "NextEra Energy", "Utilities"),
    ("DUK", "Duke Energy Corp.", "Utilities"),
    ("SO", "Southern Company", "Utilities"),
    ("D", "Dominion Energy", "Utilities"),
    ("AEP", "American Electric Power", "Utilities"),
    ("SRE", "Sempra Energy", "Utilities"),
    ("EXC", "Exelon Corp.", "Utilities"),
]


def fetch_sp500_constituents(offline: bool = False) -> pd.DataFrame:
    """
    Fetch S&P 500 constituents with GICS sector mapping.

    Primary: Wikipedia table via pd.read_html().
    Fallback: hard-coded list above.
    Cache: refreshed weekly.

    Returns DataFrame with columns: Symbol, Security, GICS Sector, GICS Sub-Industry.
    """
    # Try cache first
    cached = _cache.load_csv(
        "sp500_constituents",
        ttl_hours=config.UNIVERSE_CACHE_TTL_DAYS * 24,
    )
    if cached is not None:
        logger.info("Loaded S&P 500 universe from cache (%d stocks)", len(cached))
        return cached

    if offline:
        logger.info("Offline mode — using fallback stock universe")
        return _build_fallback_df()

    # Fetch from Wikipedia
    try:
        import requests, io

        logger.info("Fetching S&P 500 constituents from Wikipedia...")
        resp = requests.get(
            config.SP500_WIKI_URL,
            headers={"User-Agent": "WISS-Analyzer/1.0"},
            timeout=15,
        )
        resp.raise_for_status()
        tables = pd.read_html(io.StringIO(resp.text))
        df = tables[0]  # First table is the constituents list

        # Standardise column names
        col_map = {}
        for col in df.columns:
            cl = str(col).lower()
            if "symbol" in cl or "ticker" in cl:
                col_map[col] = "Symbol"
            elif "security" in cl or "company" in cl:
                col_map[col] = "Security"
            elif "gics sector" in cl or "sector" in cl:
                col_map[col] = "GICS Sector"
            elif "sub-industry" in cl or "sub industry" in cl:
                col_map[col] = "GICS Sub-Industry"

        df = df.rename(columns=col_map)

        # Keep only columns we need
        keep = [c for c in ["Symbol", "Security", "GICS Sector", "GICS Sub-Industry"] if c in df.columns]
        df = df[keep].copy()

        # Clean ticker symbols (some have dots like BRK.B)
        if "Symbol" in df.columns:
            df["Symbol"] = df["Symbol"].str.replace(".", "-", regex=False)

        _cache.save_csv("sp500_constituents", df)
        logger.info("Fetched %d S&P 500 constituents", len(df))
        return df

    except Exception as e:
        logger.warning("Wikipedia fetch failed: %s. Using fallback.", e)
        return _build_fallback_df()


def _build_fallback_df() -> pd.DataFrame:
    """Build DataFrame from hard-coded fallback list."""
    df = pd.DataFrame(_FALLBACK_STOCKS, columns=["Symbol", "Security", "GICS Sector"])
    df["GICS Sub-Industry"] = ""
    return df


def get_tickers_for_sectors(
    sectors: list[str],
    universe: pd.DataFrame,
) -> pd.DataFrame:
    """Filter universe to tickers in the given GICS sectors."""
    if "GICS Sector" not in universe.columns:
        return universe
    mask = universe["GICS Sector"].isin(sectors)
    return universe[mask].copy()


def load_custom_universe(filepath: str) -> pd.DataFrame:
    """
    Load user-provided CSV universe.

    Expected columns: Symbol (or Ticker), GICS Sector (or Sector).
    """
    try:
        df = pd.read_csv(filepath)
    except FileNotFoundError:
        raise FileNotFoundError(f"Custom universe file not found: {filepath}")
    except Exception as e:
        raise ValueError(f"Cannot read custom universe '{filepath}': {e}")
    # Normalise column names
    col_map = {}
    for col in df.columns:
        cl = col.lower().strip()
        if cl in ("symbol", "ticker"):
            col_map[col] = "Symbol"
        elif cl in ("sector", "gics sector"):
            col_map[col] = "GICS Sector"
        elif cl in ("security", "company", "name"):
            col_map[col] = "Security"
    df = df.rename(columns=col_map)
    if "Security" not in df.columns:
        df["Security"] = ""
    if "GICS Sub-Industry" not in df.columns:
        df["GICS Sub-Industry"] = ""
    return df
