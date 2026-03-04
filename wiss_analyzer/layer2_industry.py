"""
WISS - Layer 2: Industry / Sector Analysis

Maps ISM industry rankings to GICS sectors, categorises into quartiles,
and applies macro rotation overlays (CSI, Building Permits).
"""

import logging
from collections import defaultdict

from . import config
from .models import WorldView, SectorRanking, IndustryView

logger = logging.getLogger(__name__)


def _compute_sector_scores(
    mfg_rankings: dict[str, int],
    svc_rankings: dict[str, int],
) -> dict[str, list[float]]:
    """
    Map ISM industry ranks to GICS sector scores.

    For each ISM industry, look up its GICS sector(s) and accumulate
    the rank value. Returns {sector: [list of rank values]}.
    """
    sector_values: dict[str, list[float]] = defaultdict(list)

    for industry, rank in {**mfg_rankings, **svc_rankings}.items():
        gics_sectors = config.ISM_TO_GICS.get(industry, [])
        for sector in gics_sectors:
            sector_values[sector].append(float(rank))

    return dict(sector_values)


def _apply_rotation_signals(
    scores: dict[str, float],
    csi: float | None,
    permits_direction: str,
) -> tuple[dict[str, float], dict[str, list[str]]]:
    """
    Adjust sector scores based on macro rotation signals.

    Returns updated scores and a dict of signal notes per sector.
    """
    signals: dict[str, list[str]] = defaultdict(list)
    adjusted = dict(scores)

    # CSI rotation
    if csi is not None:
        if csi > config.CSI_BULLISH_THRESHOLD:
            if "Consumer Discretionary" in adjusted:
                adjusted["Consumer Discretionary"] += config.ROTATION_BOOST
                signals["Consumer Discretionary"].append(f"CSI={csi:.0f} (>{config.CSI_BULLISH_THRESHOLD}) favors discretionary")
        elif csi < config.CSI_BEARISH_THRESHOLD:
            if "Consumer Staples" in adjusted:
                adjusted["Consumer Staples"] += config.ROTATION_BOOST
                signals["Consumer Staples"].append(f"CSI={csi:.0f} (<{config.CSI_BEARISH_THRESHOLD}) favors staples")
            if "Consumer Discretionary" in adjusted:
                adjusted["Consumer Discretionary"] -= config.ROTATION_BOOST
                signals["Consumer Discretionary"].append(f"CSI={csi:.0f} warns against discretionary")

    # Building Permits rotation
    if permits_direction == "falling":
        if "Real Estate" in adjusted:
            adjusted["Real Estate"] -= config.ROTATION_BOOST
            signals["Real Estate"].append("Building Permits falling — avoid Real Estate")
    elif permits_direction == "rising":
        if "Real Estate" in adjusted:
            adjusted["Real Estate"] += config.ROTATION_BOOST * 0.5
            signals["Real Estate"].append("Building Permits rising — supports Real Estate")

    return adjusted, dict(signals)


def _categorize_sectors(
    scores: dict[str, float],
    signals: dict[str, list[str]],
) -> list[SectorRanking]:
    """
    Divide sectors into 4 quartiles based on scores.

    Returns list of SectorRanking sorted best-to-worst.
    """
    if not scores:
        return []

    sorted_sectors = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    n = len(sorted_sectors)

    rankings = []
    for i, (sector, score) in enumerate(sorted_sectors):
        # Percentile-based quartiles (handles any n correctly)
        pct = i / n
        if pct < 0.25:
            category = "Very Positive"
            invest_signal = "BUY"
        elif pct < 0.50:
            category = "Slightly Positive"
            invest_signal = "BUY"
        elif pct < 0.75:
            category = "Slightly Negative"
            invest_signal = "HOLD"
        else:
            category = "Very Negative"
            invest_signal = "AVOID"

        rankings.append(SectorRanking(
            gics_sector=sector,
            category=category,
            ism_score=score,
            macro_signals=signals.get(sector, []),
            invest_signal=invest_signal,
        ))

    return rankings


def run_layer2(world: WorldView) -> IndustryView:
    """
    Execute Layer 2: Industry & Sector ranking.

    1. Extract ISM rankings from WorldView
    2. Map ISM industries to GICS sectors
    3. Compute average rank per sector
    4. Apply macro rotation overlays
    5. Categorize into quartiles
    """
    logger.info("=" * 60)
    logger.info("LAYER 2: Industry / Sector Analysis")
    logger.info("=" * 60)

    # Get ISM rankings
    mfg_rankings = {}
    svc_rankings = {}

    if world.ism_mfg:
        mfg_rankings = world.ism_mfg.get("rankings", {})
        logger.info("  ISM Manufacturing: %d industries ranked", len(mfg_rankings))
    else:
        logger.warning("  No ISM Manufacturing data — sector ranking will be limited")

    if world.ism_svc:
        svc_rankings = world.ism_svc.get("rankings", {})
        logger.info("  ISM Services: %d industries ranked", len(svc_rankings))
    else:
        logger.warning("  No ISM Services data — sector ranking will be limited")

    # Compute per-sector scores
    sector_values = _compute_sector_scores(mfg_rankings, svc_rankings)

    if not sector_values:
        # No ISM data at all — treat all sectors equally
        logger.warning("  No ISM data available — all sectors scored equally")
        sector_scores = {s: 0.0 for s in config.GICS_SECTORS}
    else:
        # Average the rank values per sector
        sector_scores = {}
        for sector in config.GICS_SECTORS:
            values = sector_values.get(sector, [])
            if values:
                sector_scores[sector] = sum(values) / len(values)
            else:
                sector_scores[sector] = 0.0  # no ISM data for this sector

    # Apply rotation overlays
    adjusted_scores, signals = _apply_rotation_signals(
        sector_scores, world.csi_value, world.building_permits_direction,
    )

    # Categorize into quartiles
    rankings = _categorize_sectors(adjusted_scores, signals)

    # Determine target/avoid sectors
    target_sectors = [r.gics_sector for r in rankings if r.invest_signal == "BUY"]
    avoid_sectors = [r.gics_sector for r in rankings if r.invest_signal == "AVOID"]

    # Log summary
    logger.info("-" * 40)
    for r in rankings:
        sig_str = f"  [{', '.join(r.macro_signals)}]" if r.macro_signals else ""
        logger.info(
            "  %s: %s (score=%.1f, signal=%s)%s",
            r.category[:5], r.gics_sector, r.ism_score, r.invest_signal, sig_str,
        )

    logger.info("  Target sectors: %s", target_sectors)
    logger.info("  Avoid sectors:  %s", avoid_sectors)

    return IndustryView(
        sector_rankings=rankings,
        target_sectors=target_sectors,
        avoid_sectors=avoid_sectors,
    )
