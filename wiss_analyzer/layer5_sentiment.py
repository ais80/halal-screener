"""
WISS - Layer 5: Sentiment & Catalyst Analysis

Scores news headlines, checks analyst recommendations,
and identifies upcoming earnings catalysts using yfinance.
"""

import logging
import time
from datetime import datetime, timedelta

import yfinance as yf

from . import config
from .models import FundamentalScore, HalalResult, SentimentResult

logger = logging.getLogger(__name__)


def _score_headlines(news_items: list[dict]) -> tuple[float, int, int, int]:
    """
    Score news headlines using keyword matching.

    Returns (score, total_count, positive_count, negative_count).
    Score ranges from -1.0 to +1.0.
    """
    if not news_items:
        return 0.0, 0, 0, 0

    positive_count = 0
    negative_count = 0
    total = len(news_items)

    for item in news_items:
        title = (item.get("title") or "").lower()

        pos = sum(1 for kw in config.POSITIVE_KEYWORDS if kw in title)
        neg = sum(1 for kw in config.NEGATIVE_KEYWORDS if kw in title)

        if pos > neg:
            positive_count += 1
        elif neg > pos:
            negative_count += 1

    score = (positive_count - negative_count) / max(total, 1)
    return score, total, positive_count, negative_count


def _get_analyst_consensus(ticker_obj: yf.Ticker) -> str | None:
    """Extract latest analyst consensus from yfinance."""
    try:
        recs = ticker_obj.recommendations
        if recs is None or recs.empty:
            return None

        # Get the most recent recommendation period
        if "strongBuy" in recs.columns:
            # New format: columns are strongBuy, buy, hold, sell, strongSell
            # Sort by index to ensure most recent is last
            latest = recs.sort_index().iloc[-1]
            scores = {
                "Strong Buy": latest.get("strongBuy", 0),
                "Buy": latest.get("buy", 0),
                "Hold": latest.get("hold", 0),
                "Sell": latest.get("sell", 0),
                "Strong Sell": latest.get("strongSell", 0),
            }
            if sum(scores.values()) == 0:
                return None
            return max(scores, key=scores.get)

        # Old format: To Grade, Action columns (most recent first)
        if "To Grade" in recs.columns:
            return str(recs.iloc[0].get("To Grade", "N/A"))

        return None
    except Exception:
        return None


def _check_earnings(ticker_obj: yf.Ticker) -> tuple[str | None, bool]:
    """Check upcoming earnings date and if within catalyst window."""
    try:
        cal = ticker_obj.calendar
        if cal is None:
            return None, False

        earnings_date = None
        if isinstance(cal, dict) and "Earnings Date" in cal:
            ed = cal["Earnings Date"]
            if isinstance(ed, list) and ed:
                earnings_date = ed[0]
            else:
                earnings_date = ed
        elif hasattr(cal, "to_dict"):
            cal_dict = cal.to_dict()
            if "Earnings Date" in cal_dict:
                ed = cal_dict["Earnings Date"]
                if isinstance(ed, dict):
                    earnings_date = list(ed.values())[0] if ed else None
                else:
                    earnings_date = ed

        if earnings_date is None:
            return None, False

        # Parse the earnings date
        if hasattr(earnings_date, "date"):
            ed_date = earnings_date.date()
        elif isinstance(earnings_date, str):
            ed_date = datetime.strptime(earnings_date[:10], "%Y-%m-%d").date()
        else:
            return str(earnings_date), False

        days_until = (ed_date - datetime.now().date()).days
        within_window = 0 <= days_until <= config.EARNINGS_CATALYST_DAYS

        return str(ed_date), within_window

    except Exception:
        return None, False


def _analyze_single(
    ticker: str,
    fund: FundamentalScore,
) -> SentimentResult:
    """Run sentiment analysis for a single stock."""
    try:
        t = yf.Ticker(ticker)
    except Exception as e:
        logger.debug("  yfinance error for %s: %s", ticker, e)
        return SentimentResult(
            ticker=ticker, sentiment_score=0.0, sentiment_label="Neutral",
        )

    # Score news headlines
    try:
        news = t.news or []
    except Exception:
        news = []

    score, total, pos, neg = _score_headlines(news)

    if score >= 0.3:
        label = "Positive"
    elif score <= -0.3:
        label = "Negative"
    else:
        label = "Neutral"

    # Analyst consensus
    consensus = _get_analyst_consensus(t)

    # Earnings catalyst
    earnings_str, within_window = _check_earnings(t)

    # Build catalyst list
    catalysts = []
    if within_window and earnings_str:
        catalysts.append(f"Earnings on {earnings_str}")
    if consensus in ("Strong Buy", "Buy"):
        catalysts.append(f"Analyst consensus: {consensus}")
    elif consensus in ("Sell", "Strong Sell"):
        catalysts.append(f"Analyst warning: {consensus}")
    if pos >= 3:
        catalysts.append(f"{pos} positive headlines recently")
    if neg >= 3:
        catalysts.append(f"{neg} negative headlines recently")

    return SentimentResult(
        ticker=ticker,
        sentiment_score=score,
        sentiment_label=label,
        headline_count=total,
        positive_count=pos,
        negative_count=neg,
        upcoming_earnings=earnings_str,
        earnings_within_2wk=within_window,
        analyst_consensus=consensus,
        catalysts=catalysts,
    )


def run_layer5(
    stocks: list[tuple[FundamentalScore, HalalResult]],
) -> list[tuple[FundamentalScore, HalalResult, SentimentResult]]:
    """
    Execute Layer 5: Sentiment & Catalyst analysis.

    For each passing stock, score news sentiment, check analyst
    recommendations, and identify upcoming catalysts.
    """
    logger.info("=" * 60)
    logger.info("LAYER 5: Sentiment & Catalyst Analysis")
    logger.info("=" * 60)

    logger.info("  Analyzing %d stocks...", len(stocks))

    results: list[tuple[FundamentalScore, HalalResult, SentimentResult]] = []

    for i, (fund, halal) in enumerate(stocks, 1):
        if i % 20 == 0:
            logger.info("  Analyzing %d/%d...", i, len(stocks))

        sentiment = _analyze_single(fund.ticker, fund)
        results.append((fund, halal, sentiment))

        time.sleep(config.YFINANCE_DELAY)

    # Summary
    pos = sum(1 for _, _, s in results if s.sentiment_label == "Positive")
    neu = sum(1 for _, _, s in results if s.sentiment_label == "Neutral")
    neg = sum(1 for _, _, s in results if s.sentiment_label == "Negative")
    catalysts = sum(1 for _, _, s in results if s.catalysts)

    logger.info("-" * 40)
    logger.info("  Positive: %d  |  Neutral: %d  |  Negative: %d", pos, neu, neg)
    logger.info("  Stocks with catalysts: %d", catalysts)

    return results
