"""
WISS - Layer 3: Fundamental Screening

Screens stocks in target sectors using yfinance fundamentals.
Applies hard filters (Beta, Market Cap) and quality scoring.
"""

import logging
import time
from collections import defaultdict

import pandas as pd
import yfinance as yf

from . import config
from .cache_manager import CacheManager
from .models import FundamentalScore, IndustryView
from .universe import get_tickers_for_sectors

logger = logging.getLogger(__name__)
_cache = CacheManager()


def _fetch_single_fundamental(ticker: str) -> FundamentalScore:
    """Fetch and evaluate a single stock's fundamentals via yfinance."""

    # Try cache first
    cached = _cache.load_fundamentals(ticker)
    if cached is not None:
        try:
            return FundamentalScore(**cached)
        except (TypeError, KeyError):
            logger.debug("  Stale cache for %s — refetching", ticker)

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
    except Exception as e:
        logger.debug("  yfinance error for %s: %s", ticker, e)
        return FundamentalScore(
            ticker=ticker, name=ticker, sector="", industry="",
            market_cap=None, pe_ratio=None, forward_pe=None,
            beta=None, debt_to_equity=None, current_ratio=None,
            earnings_date=None, passed=False,
            reject_reasons=["yfinance data unavailable"],
        )

    name = info.get("shortName") or info.get("longName") or ticker
    sector = info.get("sector", "")
    industry = info.get("industry", "")
    market_cap = info.get("marketCap")
    pe_ratio = info.get("trailingPE")
    forward_pe = info.get("forwardPE")
    beta = info.get("beta")
    debt_to_equity = info.get("debtToEquity")
    current_ratio = info.get("currentRatio")

    # Earnings date
    earnings_date = None
    try:
        cal = t.calendar
        if cal is not None:
            if isinstance(cal, dict) and "Earnings Date" in cal:
                ed = cal["Earnings Date"]
                if isinstance(ed, list) and ed:
                    earnings_date = str(ed[0])
                else:
                    earnings_date = str(ed)
            elif isinstance(cal, pd.DataFrame) and "Earnings Date" in cal.index:
                earnings_date = str(cal.loc["Earnings Date"].iloc[0])
    except Exception:
        pass

    # Hard filters
    reject_reasons = []
    if beta is not None and beta > config.BETA_MAX:
        reject_reasons.append(f"Beta {beta:.2f} > {config.BETA_MAX}")
    if market_cap is not None and market_cap < config.MIN_MARKET_CAP:
        reject_reasons.append(f"Market Cap ${market_cap/1e9:.1f}B < ${config.MIN_MARKET_CAP/1e9:.0f}B")

    passed = len(reject_reasons) == 0

    # Quality score (0-20)
    quality_score = 0.0
    # (P/E comparison to sector average is done in run_layer3 after collecting all)
    # Forward P/E < Trailing P/E means earnings growth expected
    if forward_pe is not None and pe_ratio is not None and forward_pe < pe_ratio:
        quality_score += 5.0
    # Low leverage
    if debt_to_equity is not None:
        # yfinance reports D/E as percentage (e.g., 150 = 1.5x)
        de_ratio = debt_to_equity / 100.0 if debt_to_equity > 10 else debt_to_equity
        if de_ratio < 1.0:
            quality_score += 5.0
    # Good liquidity
    if current_ratio is not None and current_ratio > 1.5:
        quality_score += 5.0

    result = FundamentalScore(
        ticker=ticker,
        name=name,
        sector=sector,
        industry=industry,
        market_cap=market_cap,
        pe_ratio=pe_ratio,
        forward_pe=forward_pe,
        beta=beta,
        debt_to_equity=debt_to_equity,
        current_ratio=current_ratio,
        earnings_date=earnings_date,
        passed=passed,
        reject_reasons=reject_reasons,
        quality_score=quality_score,
    )

    # Cache the result
    _cache.save_fundamentals(ticker, {
        "ticker": result.ticker, "name": result.name,
        "sector": result.sector, "industry": result.industry,
        "market_cap": result.market_cap, "pe_ratio": result.pe_ratio,
        "forward_pe": result.forward_pe, "beta": result.beta,
        "debt_to_equity": result.debt_to_equity,
        "current_ratio": result.current_ratio,
        "earnings_date": result.earnings_date,
        "passed": result.passed,
        "reject_reasons": result.reject_reasons,
        "quality_score": result.quality_score,
    })

    return result


def _adjust_pe_scores(
    results: list[FundamentalScore],
) -> None:
    """Add +5 quality points for stocks with P/E below their sector average."""
    # Group by sector
    sector_pes: dict[str, list[float]] = defaultdict(list)
    for r in results:
        if r.pe_ratio is not None and r.pe_ratio > 0:
            sector_pes[r.sector].append(r.pe_ratio)

    # Compute averages
    sector_avg: dict[str, float] = {}
    for sector, pes in sector_pes.items():
        sector_avg[sector] = sum(pes) / len(pes) if pes else 0

    # Adjust scores
    for r in results:
        if r.pe_ratio is not None and r.sector in sector_avg:
            if 0 < r.pe_ratio < sector_avg[r.sector]:
                r.quality_score += 5.0


def run_layer3(
    industry_view: IndustryView,
    universe: pd.DataFrame,
    sectors_override: list[str] | None = None,
) -> list[FundamentalScore]:
    """
    Execute Layer 3: Fundamental screening.

    1. Get tickers for target sectors from universe
    2. Fetch fundamentals for each ticker (with rate limiting)
    3. Apply hard filters and quality scoring
    4. Return sorted list (highest quality first)
    """
    logger.info("=" * 60)
    logger.info("LAYER 3: Fundamental Screening")
    logger.info("=" * 60)

    # Determine target sectors
    if sectors_override:
        target_sectors = sectors_override
    else:
        target_sectors = industry_view.target_sectors

    if not target_sectors:
        # No sector preference — screen all
        target_sectors = config.GICS_SECTORS
        logger.warning("  No target sectors — screening all sectors")

    logger.info("  Target sectors: %s", target_sectors)

    # Get tickers in target sectors
    filtered = get_tickers_for_sectors(target_sectors, universe)
    tickers = filtered["Symbol"].tolist() if "Symbol" in filtered.columns else []
    logger.info("  Stocks to screen: %d", len(tickers))

    if not tickers:
        logger.warning("  No stocks found in target sectors")
        return []

    # Screen each ticker
    results: list[FundamentalScore] = []
    passed_count = 0
    failed_count = 0

    for i, ticker in enumerate(tickers, 1):
        if i % 20 == 0:
            logger.info("  Screening %d/%d...", i, len(tickers))

        result = _fetch_single_fundamental(ticker)
        results.append(result)

        if result.passed:
            passed_count += 1
        else:
            failed_count += 1

        time.sleep(config.YFINANCE_DELAY)

    # Adjust P/E scores relative to sector averages
    _adjust_pe_scores(results)

    # Sort by quality score (passed first, then by score)
    results.sort(key=lambda r: (r.passed, r.quality_score), reverse=True)

    logger.info("-" * 40)
    logger.info("  Passed: %d  |  Rejected: %d  |  Total: %d", passed_count, failed_count, len(results))

    # Show top 10 passing stocks
    passing = [r for r in results if r.passed]
    for r in passing[:10]:
        pe_str = f"P/E={r.pe_ratio:.1f}" if r.pe_ratio else "P/E=N/A"
        beta_str = f"Beta={r.beta:.2f}" if r.beta else "Beta=N/A"
        logger.info("  %s %-20s %s %s Score=%.0f", r.ticker.ljust(6), r.name[:20], pe_str, beta_str, r.quality_score)

    return results
