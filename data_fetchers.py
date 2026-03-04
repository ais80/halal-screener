"""
SABR World Economic View - Data Fetchers

Pulls macro-economic data from FRED, European Commission, and Yahoo Finance.
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# FRED API helper
# ---------------------------------------------------------------------------

def _fred_fetch(series_id: str, start: str | None = None) -> pd.Series:
    """Fetch a single FRED series. Returns a pandas Series indexed by date."""
    from fredapi import Fred

    fred = Fred(api_key=config.FRED_API_KEY)
    if start is None:
        start = (datetime.now() - timedelta(days=config.HISTORY_MONTHS * 31)).strftime("%Y-%m-%d")
    data = fred.get_series(series_id, observation_start=start)
    data = data.dropna()
    data.index = pd.to_datetime(data.index)
    return data


def fetch_fred_series(series_map: dict[str, str]) -> pd.DataFrame:
    """
    Fetch multiple FRED series into a DataFrame.
    series_map: {indicator_name: series_id}
    Returns DataFrame with DatetimeIndex and one column per indicator.
    """
    frames = {}
    for name, sid in series_map.items():
        try:
            s = _fred_fetch(sid)
            s.name = name
            frames[name] = s
            logger.info("  Fetched %s (%s): %d observations", name, sid, len(s))
        except Exception as e:
            logger.warning("  Failed to fetch %s (%s): %s", name, sid, e)
    if not frames:
        return pd.DataFrame()
    df = pd.DataFrame(frames)
    df.index.name = "Date"
    return df


# ---------------------------------------------------------------------------
# US data
# ---------------------------------------------------------------------------

def fetch_us_data() -> pd.DataFrame:
    """Fetch all US indicators from FRED."""
    logger.info("Fetching US data from FRED...")
    df = fetch_fred_series(config.US_SERIES)

    # Derive CPI YoY % change
    if "CPI (All Urban)" in df.columns:
        cpi = df["CPI (All Urban)"].dropna()
        cpi_yoy = cpi.pct_change(periods=12) * 100
        df["CPI YoY %"] = cpi_yoy

    return df


# ---------------------------------------------------------------------------
# UK data
# ---------------------------------------------------------------------------

def fetch_uk_data() -> pd.DataFrame:
    """Fetch UK indicators from FRED."""
    logger.info("Fetching UK data from FRED...")
    return fetch_fred_series(config.UK_SERIES)


# ---------------------------------------------------------------------------
# China data
# ---------------------------------------------------------------------------

def fetch_china_data() -> pd.DataFrame:
    """Fetch China indicators from FRED."""
    logger.info("Fetching China data from FRED...")
    df = fetch_fred_series(config.CHINA_SERIES)

    # Derive China CPI YoY
    if "China CPI YoY" in df.columns:
        cpi = df["China CPI YoY"].dropna()
        cpi_yoy = cpi.pct_change(periods=12) * 100
        df["China CPI YoY %"] = cpi_yoy

    return df


# ---------------------------------------------------------------------------
# EU ESI data (FRED fallback - OECD Consumer Confidence proxies)
# ---------------------------------------------------------------------------

def fetch_eu_esi_data() -> pd.DataFrame:
    """
    Fetch EU Economic Sentiment Indicator proxies from FRED.

    The EC's own ESI Excel download URL changes frequently, so we use
    OECD Consumer Confidence Indicators from FRED as a reliable proxy.
    These are normalised with 100 = long-term average, similar to ESI.
    """
    logger.info("Fetching EU ESI data from FRED...")
    return fetch_fred_series(config.EU_ESI_FRED_SERIES)


def fetch_eu_esi_from_ec() -> pd.DataFrame | None:
    """
    Attempt to download the EU ESI time series from the European Commission.
    Returns DataFrame or None if download fails.
    """
    logger.info("Attempting EU ESI download from European Commission...")
    try:
        import io
        import zipfile

        resp = requests.get(config.EU_ESI_URL, timeout=30)
        resp.raise_for_status()

        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            # Look for the main ESI data file
            xlsx_files = [f for f in zf.namelist() if f.endswith((".xlsx", ".xls"))]
            if not xlsx_files:
                logger.warning("No Excel file found in EU ESI zip")
                return None

            with zf.open(xlsx_files[0]) as f:
                df = pd.read_excel(f, sheet_name=0)
                logger.info("  Downloaded EU ESI data: %d rows", len(df))
                return df

    except Exception as e:
        logger.warning("  EU ESI download failed: %s. Using FRED fallback.", e)
        return None


# ---------------------------------------------------------------------------
# S&P 500 data
# ---------------------------------------------------------------------------

def fetch_sp500_data() -> pd.DataFrame:
    """Fetch S&P 500 monthly close prices using yfinance."""
    logger.info("Fetching S&P 500 data from Yahoo Finance...")
    try:
        import yfinance as yf

        start = (datetime.now() - timedelta(days=config.HISTORY_MONTHS * 31)).strftime("%Y-%m-%d")
        ticker = yf.Ticker(config.SP500_TICKER)
        hist = ticker.history(start=start, interval="1mo")

        if hist.empty:
            logger.warning("  No S&P 500 data returned")
            return pd.DataFrame()

        df = hist[["Close"]].copy()
        df.columns = ["S&P 500 Close"]
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df.index.name = "Date"

        # Calculate QoQ returns (3-month)
        df["S&P 500 QoQ %"] = df["S&P 500 Close"].pct_change(periods=3) * 100

        logger.info("  Fetched S&P 500: %d months", len(df))
        return df

    except Exception as e:
        logger.warning("  Failed to fetch S&P 500 data: %s", e)
        return pd.DataFrame()


# ---------------------------------------------------------------------------
# Cache management
# ---------------------------------------------------------------------------

def save_to_cache(df: pd.DataFrame, name: str) -> None:
    """Save DataFrame to CSV cache."""
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = config.CACHE_DIR / f"{name}.csv"
    df.to_csv(path)
    logger.info("  Cached %s -> %s", name, path)


def load_from_cache(name: str) -> pd.DataFrame | None:
    """Load DataFrame from CSV cache. Returns None if not found."""
    path = config.CACHE_DIR / f"{name}.csv"
    if path.exists():
        df = pd.read_csv(path, index_col=0, parse_dates=True)
        logger.info("  Loaded %s from cache (%d rows)", name, len(df))
        return df
    return None


# ---------------------------------------------------------------------------
# ISM Report caching (JSON-based — hierarchical data with lists/dicts)
# ---------------------------------------------------------------------------

def fetch_ism_data(pdf_path: str, type_hint: str | None = None) -> dict:
    """
    Parse an ISM PDF and cache the result.

    Args:
        pdf_path: Path to the ISM Report on Business PDF.
        type_hint: "manufacturing" or "services" (auto-detected if None).

    Returns:
        Dict with report data (serialized ISMReport fields).
    """
    from ism_extractor import parse_ism_pdf

    report = parse_ism_pdf(pdf_path, type_hint=type_hint)

    data = {
        "report_type": report.report_type,
        "report_month": report.report_month,
        "report_year": report.report_year,
        "headline_pmi": report.headline_pmi,
        "sub_indices": report.sub_indices,
        "growth_industries": report.growth_industries,
        "contraction_industries": report.contraction_industries,
        "rankings": report.rankings,
        "sub_index_rankings": report.sub_index_rankings,
    }

    cache_name = f"ism_{report.report_type}_{report.report_year}_{report.report_month:02d}"
    save_ism_to_cache(data, cache_name)

    return data


def save_ism_to_cache(data: dict, name: str) -> None:
    """Save ISM report data as JSON cache."""
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = config.CACHE_DIR / f"{name}.json"
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    logger.info("  Cached ISM data -> %s", path)


def load_ism_from_cache(report_type: str, year: int, month: int) -> dict | None:
    """Load a specific cached ISM report. Returns None if not found."""
    name = f"ism_{report_type}_{year}_{month:02d}"
    path = config.CACHE_DIR / f"{name}.json"
    if path.exists():
        with open(path) as f:
            data = json.load(f)
        logger.info("  Loaded ISM cache: %s", path.name)
        return data
    return None


def load_all_ism_from_cache(report_type: str) -> list[dict]:
    """
    Load ALL cached ISM reports for a given type.

    Returns list of dicts sorted by (year, month), for populating
    all available months in the Excel sheet.
    """
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    pattern = f"ism_{report_type}_*.json"
    results = []
    for path in sorted(config.CACHE_DIR.glob(pattern)):
        try:
            with open(path) as f:
                data = json.load(f)
            results.append(data)
            logger.info("  Loaded ISM cache: %s", path.name)
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("  Skipping corrupt ISM cache %s: %s", path.name, e)

    results.sort(key=lambda d: (d.get("report_year", 0), d.get("report_month", 0)))
    return results


# ---------------------------------------------------------------------------
# Master fetch function
# ---------------------------------------------------------------------------

def fetch_all(offline: bool = False) -> dict[str, pd.DataFrame]:
    """
    Fetch all data. Returns dict keyed by region/source name.
    If offline=True, loads from cache only.
    """
    datasets = {}

    fetchers = {
        "us":       fetch_us_data,
        "uk":       fetch_uk_data,
        "china":    fetch_china_data,
        "eu_esi":   fetch_eu_esi_data,
        "sp500":    fetch_sp500_data,
    }

    for key, fetcher in fetchers.items():
        if offline:
            cached = load_from_cache(key)
            if cached is not None:
                datasets[key] = cached
            else:
                logger.warning("No cache for '%s' - skipping in offline mode", key)
        else:
            try:
                df = fetcher()
                if df is not None and not df.empty:
                    datasets[key] = df
                    save_to_cache(df, key)
            except Exception as e:
                logger.error("Error fetching %s: %s", key, e)
                # Try cache as fallback
                cached = load_from_cache(key)
                if cached is not None:
                    logger.info("  Using cached data for %s", key)
                    datasets[key] = cached

    return datasets
