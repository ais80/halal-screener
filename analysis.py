"""
SABR World Economic View - Analysis Engine

Threshold detection, trend analysis, and stance determination per region.
"""

from dataclasses import dataclass, field
import logging

import pandas as pd
import numpy as np

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class IndicatorReading:
    """A single indicator's current state."""
    name: str
    latest_value: float | None
    latest_date: str | None
    prev_value: float | None
    direction: str        # "rising", "falling", "flat"
    momentum: str         # "accelerating", "decelerating", "steady"
    signal: str           # "bullish", "bearish", "neutral", "cautious"
    threshold_note: str   # human-readable note about threshold


@dataclass
class RegionStance:
    """Overall stance for a region."""
    region: str
    stance: str                                     # BULLISH / NEUTRAL / BEARISH
    color: str                                      # green / amber / red
    headline: str                                   # one-line summary
    indicators: list[IndicatorReading] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Direction & momentum helpers
# ---------------------------------------------------------------------------

def _direction(series: pd.Series, periods: int = 1) -> str:
    """Determine if series is rising/falling based on last `periods` changes."""
    recent = series.dropna().tail(periods + 1)
    if len(recent) < 2:
        return "flat"
    diff = recent.iloc[-1] - recent.iloc[-2]
    if abs(diff) < 1e-6:
        return "flat"
    return "rising" if diff > 0 else "falling"


def _momentum(series: pd.Series) -> str:
    """Check if the rate of change is accelerating or decelerating."""
    recent = series.dropna().tail(4)
    if len(recent) < 3:
        return "steady"
    changes = recent.diff().dropna()
    if len(changes) < 2:
        return "steady"
    accel = changes.iloc[-1] - changes.iloc[-2]
    if abs(accel) < 0.05:
        return "steady"
    return "accelerating" if accel > 0 else "decelerating"


def _latest(series: pd.Series) -> tuple[float | None, str | None]:
    """Get latest non-NaN value and its date."""
    clean = series.dropna()
    if clean.empty:
        return None, None
    val = float(clean.iloc[-1])
    date = str(clean.index[-1].date()) if hasattr(clean.index[-1], "date") else str(clean.index[-1])
    return val, date


def _prev(series: pd.Series) -> float | None:
    """Get the previous non-NaN value."""
    clean = series.dropna()
    if len(clean) < 2:
        return None
    return float(clean.iloc[-2])


# ---------------------------------------------------------------------------
# PMI interpretation (ISM Manufacturing & Services)
# ---------------------------------------------------------------------------

def _pmi_signal(value: float | None, direction: str) -> tuple[str, str]:
    """
    PMI interpretation per SABR methodology:
      >50 & rising   = Bullish
      >50 & falling  = Cautious (first slow above 50 = warning)
      <50 & falling  = Bearish
      <50 & rising   = Prepare  (first grow below 50 = opportunity)
    """
    if value is None:
        return "neutral", "No data"

    threshold = config.THRESHOLDS["PMI"]["expansion"]

    if value > threshold and direction == "rising":
        return "bullish", f"PMI {value:.1f} > {threshold} & rising"
    elif value > threshold and direction in ("falling", "flat"):
        return "cautious", f"PMI {value:.1f} > {threshold} but slowing - caution"
    elif value <= threshold and direction in ("falling", "flat"):
        return "bearish", f"PMI {value:.1f} < {threshold} & falling"
    elif value <= threshold and direction == "rising":
        return "cautious", f"PMI {value:.1f} < {threshold} but recovering"
    return "neutral", f"PMI {value:.1f}"


# ---------------------------------------------------------------------------
# OECD Manufacturing Confidence (percentage balance, centered at 0)
# ---------------------------------------------------------------------------

def _oecd_mfg_signal(value: float | None, direction: str) -> tuple[str, str]:
    """
    OECD Manufacturing Confidence interpretation.
    Percentage balance: >0 = expansion, <0 = contraction.
    Analogous to ISM PMI where 50 = neutral, but centered at 0.
    """
    if value is None:
        return "neutral", "No data"

    if value > 0 and direction == "rising":
        return "bullish", f"Mfg Conf {value:+.1f} > 0 & rising"
    elif value > 0 and direction in ("falling", "flat"):
        return "cautious", f"Mfg Conf {value:+.1f} > 0 but slowing"
    elif value <= 0 and direction in ("falling", "flat"):
        return "bearish", f"Mfg Conf {value:+.1f} < 0 & falling"
    elif value <= 0 and direction == "rising":
        return "cautious", f"Mfg Conf {value:+.1f} < 0 but recovering"
    return "neutral", f"Mfg Conf {value:+.1f}"


# ---------------------------------------------------------------------------
# Consumer Sentiment interpretation
# ---------------------------------------------------------------------------

def _csi_signal(value: float | None) -> tuple[str, str]:
    """
    CSI zones per SABR methodology:
      >80       = Bullish
      70-80     = Neutral
      60-70     = Bearish
      <60       = Very Bearish
    """
    if value is None:
        return "neutral", "No data"

    t = config.THRESHOLDS["CSI"]
    if value >= t["bullish"]:
        return "bullish", f"CSI {value:.1f} >= {t['bullish']} (bullish zone)"
    elif value >= t["neutral_low"]:
        return "neutral", f"CSI {value:.1f} in {t['neutral_low']}-{t['neutral_high']} (neutral zone)"
    elif value >= t["bearish"]:
        return "bearish", f"CSI {value:.1f} in {t['bearish']}-{t['neutral_low']} (bearish zone)"
    else:
        return "bearish", f"CSI {value:.1f} < {t['bearish']} (very bearish zone)"


# ---------------------------------------------------------------------------
# EU ESI interpretation
# ---------------------------------------------------------------------------

def _esi_signal(value: float | None, direction: str) -> tuple[str, str]:
    """
    EU confidence indicator interpretation.
    OECD Consumer Confidence: percentage balance centered at 0.
      >0 & rising = bullish, >0 & falling = cautious
      <0 & falling = bearish, <0 & rising = cautious
    EU ESI: centered at 100 (same logic shifted).
    """
    if value is None:
        return "neutral", "No data"

    # Auto-detect scale: if values are large (>50) it's ESI (centered at 100),
    # otherwise it's OECD percentage balance (centered at 0)
    if abs(value) > 50:
        baseline = config.THRESHOLDS["EU_ESI"]["baseline"]  # 100
        label = "ESI"
    else:
        baseline = 0
        label = "Conf"

    if value > baseline and direction == "rising":
        return "bullish", f"{label} {value:.1f} > {baseline} & rising"
    elif value > baseline:
        return "cautious", f"{label} {value:.1f} > {baseline} but slowing"
    elif value <= baseline and direction in ("falling", "flat"):
        return "bearish", f"{label} {value:.1f} < {baseline} & falling"
    else:
        return "cautious", f"{label} {value:.1f} < {baseline} but recovering"


# ---------------------------------------------------------------------------
# Analyze a single indicator
# ---------------------------------------------------------------------------

def analyze_indicator(name: str, series: pd.Series, region: str) -> IndicatorReading:
    """Produce an IndicatorReading for one series."""
    val, date = _latest(series)
    prev = _prev(series)
    dirn = _direction(series)
    mom = _momentum(series)

    # Apply the correct signal logic based on indicator type
    if "PMI" in name:
        signal, note = _pmi_signal(val, dirn)
    elif "Mfg Confidence" in name:
        # OECD manufacturing confidence: percentage balance centered at 0
        # >0 = expansion, <0 = contraction (analogous to PMI 50 threshold)
        signal, note = _oecd_mfg_signal(val, dirn)
    elif "Consumer Sentiment" in name or "CSI" in name:
        signal, note = _csi_signal(val)
    elif "ESI" in name or "Consumer Conf" in name:
        signal, note = _esi_signal(val, dirn)
    else:
        # Generic: just report direction
        signal = "neutral"
        note = f"{val:.2f}" if val is not None else "No data"

    return IndicatorReading(
        name=name,
        latest_value=val,
        latest_date=date,
        prev_value=prev,
        direction=dirn,
        momentum=mom,
        signal=signal,
        threshold_note=note,
    )


# ---------------------------------------------------------------------------
# Region-level stance
# ---------------------------------------------------------------------------

def _aggregate_stance(indicators: list[IndicatorReading]) -> tuple[str, str, str]:
    """
    Aggregate individual indicator signals into a region stance.
    Returns (stance, color, headline).
    """
    signals = [i.signal for i in indicators if i.signal != "neutral"]
    if not signals:
        return "NEUTRAL", "amber", "Insufficient data for stance"

    bullish = sum(1 for s in signals if s == "bullish")
    bearish = sum(1 for s in signals if s == "bearish")
    cautious = sum(1 for s in signals if s == "cautious")
    total = len(signals)

    bull_pct = bullish / total
    bear_pct = bearish / total

    if bull_pct >= 0.5:
        return "BULLISH", "green", f"{bullish}/{total} indicators bullish"
    elif bear_pct >= 0.5:
        return "BEARISH", "red", f"{bearish}/{total} indicators bearish"
    else:
        return "NEUTRAL", "amber", f"Mixed signals: {bullish}B/{cautious}C/{bearish}Be of {total}"


def analyze_us(data: pd.DataFrame) -> RegionStance:
    """Analyze all US indicators."""
    indicators = []
    for col in data.columns:
        # Skip derived columns that are just raw CPI
        if col == "CPI (All Urban)":
            continue
        indicators.append(analyze_indicator(col, data[col], "US"))

    stance, color, headline = _aggregate_stance(indicators)
    return RegionStance(
        region="US",
        stance=stance,
        color=color,
        headline=headline,
        indicators=indicators,
    )


def analyze_uk(data: pd.DataFrame) -> RegionStance:
    """Analyze UK indicators."""
    indicators = []
    for col in data.columns:
        indicators.append(analyze_indicator(col, data[col], "UK"))

    stance, color, headline = _aggregate_stance(indicators)
    return RegionStance(
        region="UK",
        stance=stance,
        color=color,
        headline=headline,
        indicators=indicators,
    )


def analyze_china(data: pd.DataFrame) -> RegionStance:
    """Analyze China indicators."""
    indicators = []
    for col in data.columns:
        if col == "China CPI YoY":
            continue  # skip raw, use derived %
        indicators.append(analyze_indicator(col, data[col], "China"))

    stance, color, headline = _aggregate_stance(indicators)
    return RegionStance(
        region="China",
        stance=stance,
        color=color,
        headline=headline,
        indicators=indicators,
    )


def analyze_eu(data: pd.DataFrame) -> RegionStance:
    """Analyze EU ESI indicators."""
    indicators = []
    for col in data.columns:
        indicators.append(analyze_indicator(col, data[col], "EU"))

    stance, color, headline = _aggregate_stance(indicators)
    return RegionStance(
        region="EU",
        stance=stance,
        color=color,
        headline=headline,
        indicators=indicators,
    )


# ---------------------------------------------------------------------------
# Global stance
# ---------------------------------------------------------------------------

def global_stance(region_stances: list[RegionStance]) -> tuple[str, str, str]:
    """
    Determine overall global stance from region stances.
    US has highest weight (50%), EU (25%), China (15%), UK (10%).
    Returns (stance, color, headline).
    """
    weights = {"US": 0.50, "EU": 0.25, "China": 0.15, "UK": 0.10}
    score_map = {"BULLISH": 1, "NEUTRAL": 0, "BEARISH": -1}

    weighted_score = 0
    for rs in region_stances:
        w = weights.get(rs.region, 0.10)
        weighted_score += w * score_map.get(rs.stance, 0)

    if weighted_score > 0.3:
        return "BULLISH", "green", f"Global weighted score: {weighted_score:+.2f}"
    elif weighted_score < -0.3:
        return "BEARISH", "red", f"Global weighted score: {weighted_score:+.2f}"
    else:
        return "NEUTRAL", "amber", f"Global weighted score: {weighted_score:+.2f}"


# ---------------------------------------------------------------------------
# Master analysis
# ---------------------------------------------------------------------------

def analyze_all(datasets: dict[str, pd.DataFrame]) -> dict:
    """
    Run full analysis on all datasets.
    Returns dict with region stances and global stance.
    """
    results = {"regions": {}, "global": {}}

    region_stances = []

    if "us" in datasets:
        us = analyze_us(datasets["us"])
        results["regions"]["US"] = us
        region_stances.append(us)

    if "eu_esi" in datasets:
        eu = analyze_eu(datasets["eu_esi"])
        results["regions"]["EU"] = eu
        region_stances.append(eu)

    if "uk" in datasets:
        uk = analyze_uk(datasets["uk"])
        results["regions"]["UK"] = uk
        region_stances.append(uk)

    if "china" in datasets:
        china = analyze_china(datasets["china"])
        results["regions"]["China"] = china
        region_stances.append(china)

    if region_stances:
        g_stance, g_color, g_headline = global_stance(region_stances)
        results["global"] = {
            "stance": g_stance,
            "color": g_color,
            "headline": g_headline,
        }

    return results
