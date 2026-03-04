"""
WISS - Layer 4: Halal Screening

Thin wrapper around the parent halal_analyzer module.
Screens each stock that passed fundamentals for AAOIFI compliance.
"""

import logging
import sys
import time
from pathlib import Path

# Ensure parent Tool/ directory is importable (idempotent guard)
_PARENT_DIR = str(Path(__file__).resolve().parent.parent)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)

from halal_fetcher import fetch_stock_data
from halal_analyzer import screen_stock

from . import config
from .models import FundamentalScore, HalalResult

logger = logging.getLogger(__name__)


def _screen_single(ticker: str) -> HalalResult:
    """Run halal screening for a single ticker."""
    try:
        stock_data = fetch_stock_data(ticker)
        result = screen_stock(stock_data)

        return HalalResult(
            ticker=ticker,
            verdict=result.verdict,
            purification_ratio=result.purification_ratio,
            criteria_details=result.criteria,
            passed=result.verdict in ("HALAL", "DOUBTFUL"),
        )
    except Exception as e:
        logger.debug("  Halal screening error for %s: %s", ticker, e)
        return HalalResult(
            ticker=ticker,
            verdict="DOUBTFUL",
            purification_ratio=None,
            criteria_details=[],
            passed=True,  # Give benefit of the doubt
        )


def run_layer4(
    fundamentals: list[FundamentalScore],
) -> list[tuple[FundamentalScore, HalalResult]]:
    """
    Execute Layer 4: Halal compliance screening.

    1. For each stock that passed Layer 3 fundamentals
    2. Run AAOIFI 4-criterion test
    3. Return paired list of (FundamentalScore, HalalResult)
    """
    logger.info("=" * 60)
    logger.info("LAYER 4: Halal Screening (AAOIFI)")
    logger.info("=" * 60)

    passing = [f for f in fundamentals if f.passed]
    logger.info("  Screening %d stocks for halal compliance...", len(passing))

    results: list[tuple[FundamentalScore, HalalResult]] = []
    halal_count = 0
    not_halal_count = 0
    doubtful_count = 0

    for i, fund in enumerate(passing, 1):
        if i % 20 == 0:
            logger.info("  Screening %d/%d...", i, len(passing))

        halal = _screen_single(fund.ticker)

        if halal.verdict == "HALAL":
            halal_count += 1
        elif halal.verdict == "NOT HALAL":
            not_halal_count += 1
        else:
            doubtful_count += 1

        results.append((fund, halal))
        time.sleep(config.YFINANCE_DELAY)

    logger.info("-" * 40)
    logger.info(
        "  HALAL: %d  |  NOT HALAL: %d  |  DOUBTFUL: %d",
        halal_count, not_halal_count, doubtful_count,
    )

    # Filter: keep HALAL and DOUBTFUL only
    filtered = [(f, h) for f, h in results if h.passed]
    logger.info("  Stocks proceeding to next layer: %d", len(filtered))

    return filtered
