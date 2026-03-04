"""
WISS - Composite Scoring

Combines all layer outputs into final StockCandidate list with weighted scoring.
"""

from . import config
from .models import StockCandidate


def build_candidates(world, industry, layer6_results, score_weights):
    """
    Combine all layer outputs into final StockCandidate list with composite scoring.
    """
    candidates = []

    # Build sector category lookup
    sector_categories = {}
    for sr in industry.sector_rankings:
        sector_categories[sr.gics_sector] = sr.category

    for fund, halal, sentiment, tech in layer6_results:
        # World score (0-20)
        world_map = {"BULLISH": 20, "NEUTRAL": 10, "BEARISH": 0}
        world_score = world_map.get(world.global_stance, 10)

        # Industry score (0-20)
        cat = sector_categories.get(fund.sector, "Slightly Negative")
        industry_map = {
            "Very Positive": 20,
            "Slightly Positive": 15,
            "Slightly Negative": 5,
            "Very Negative": 0,
        }
        industry_score = industry_map.get(cat, 5)

        # Fundamentals score (0-20) — already computed in Layer 3
        fund_score = min(fund.quality_score, 20.0)

        # Halal score (0-15)
        if halal is None:
            halal_score = 15.0  # skip-halal mode: full points
        elif halal.verdict == "HALAL":
            halal_score = 15.0
        elif halal.verdict == "DOUBTFUL":
            halal_score = 5.0
        else:
            halal_score = 0.0

        # Sentiment score (0-10)
        sent_map = {"Positive": 10, "Neutral": 5, "Negative": 0}
        sent_score = sent_map.get(sentiment.sentiment_label, 5)

        # Technical score (0-15)
        tech_score = 0.0
        if tech.trend_aligned:
            tech_score += 5.0
        if config.RSI_OVERSOLD < tech.rsi_14 < config.RSI_OVERBOUGHT:
            tech_score += 5.0
        if tech.weekly_positive_streak >= config.MIN_WEEKLY_STREAK:
            tech_score += 5.0

        composite = world_score + industry_score + fund_score + halal_score + sent_score + tech_score

        # Determine action
        if composite >= config.SCORE_BUY_THRESHOLD:
            action = "BUY"
        elif composite >= config.SCORE_WATCH_THRESHOLD:
            action = "WATCH"
        else:
            action = "AVOID"

        candidates.append(StockCandidate(
            ticker=fund.ticker,
            name=fund.name,
            sector=fund.sector,
            composite_score=composite,
            fundamentals=fund,
            halal=halal,
            sentiment=sentiment,
            technicals=tech,
            entry_price=tech.suggested_entry,
            stop_loss=tech.stop_loss,
            target_price=tech.soft_target,
            action=action,
        ))

    # Sort by composite score descending
    candidates.sort(key=lambda c: c.composite_score, reverse=True)
    return candidates
