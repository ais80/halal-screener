"""
WISS - Data Models

All dataclasses for the analysis pipeline. Each layer produces output
that feeds the next.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

# Ensure parent Tool/ directory is importable
_PARENT_DIR = str(Path(__file__).resolve().parent.parent)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)

# Re-export parent types used throughout the pipeline
from analysis import RegionStance, IndicatorReading


@dataclass
class WorldView:
    """Output of Layer 1 — macro stance across regions."""
    region_stances: dict[str, RegionStance]
    global_stance: str                        # BULLISH / NEUTRAL / BEARISH
    global_score: float                       # weighted score
    global_headline: str
    datasets: dict[str, pd.DataFrame]        # raw data for correlation layer
    ism_mfg: dict | None                     # latest ISM manufacturing report
    ism_svc: dict | None                     # latest ISM services report
    ism_all: dict                            # {"manufacturing": [...], "services": [...]}
    csi_value: float | None                  # latest UoM Consumer Sentiment
    building_permits_direction: str          # "rising" / "falling" / "flat"
    timestamp: str


@dataclass
class SectorRanking:
    """A single GICS sector's assessment from Layer 2."""
    gics_sector: str
    category: str              # "Very Positive" / "Slightly Positive" / "Slightly Negative" / "Very Negative"
    ism_score: float           # average ISM rank from mapped industries
    macro_signals: list[str]   # e.g. ["CSI>80 favors", "Permits falling warns"]
    invest_signal: str         # "BUY" / "HOLD" / "AVOID"


@dataclass
class IndustryView:
    """Output of Layer 2 — sector classification."""
    sector_rankings: list[SectorRanking]
    target_sectors: list[str]      # sectors to screen stocks in
    avoid_sectors: list[str]       # sectors to avoid


@dataclass
class FundamentalScore:
    """Stock fundamental assessment from Layer 3."""
    ticker: str
    name: str
    sector: str
    industry: str
    market_cap: float | None
    pe_ratio: float | None
    forward_pe: float | None
    beta: float | None
    debt_to_equity: float | None
    current_ratio: float | None
    earnings_date: str | None
    passed: bool
    reject_reasons: list[str] = field(default_factory=list)
    quality_score: float = 0.0     # 0-20 sub-score


@dataclass
class HalalResult:
    """Output of Layer 4 per stock."""
    ticker: str
    verdict: str                   # HALAL / NOT HALAL / DOUBTFUL
    purification_ratio: float | None
    criteria_details: list = field(default_factory=list)
    passed: bool = False


@dataclass
class SentimentResult:
    """Output of Layer 5 per stock."""
    ticker: str
    sentiment_score: float         # -1.0 to +1.0
    sentiment_label: str           # Positive / Neutral / Negative
    headline_count: int = 0
    positive_count: int = 0
    negative_count: int = 0
    upcoming_earnings: str | None = None
    earnings_within_2wk: bool = False
    analyst_consensus: str | None = None
    catalysts: list[str] = field(default_factory=list)


@dataclass
class TechnicalResult:
    """Output of Layer 6 per stock."""
    ticker: str
    current_price: float
    rsi_14: float
    sma_20: float
    sma_50: float
    sma_200: float
    atr_14: float
    weekly_positive_streak: int
    trend_aligned: bool            # price > SMA50 and SMA200
    entry_signal: bool             # all conditions met
    suggested_entry: float
    stop_loss: float               # entry - 10%
    soft_target: float             # entry + 30%
    warnings: list[str] = field(default_factory=list)


@dataclass
class StockCandidate:
    """Final unified result for one stock, combining all layers."""
    ticker: str
    name: str
    sector: str
    composite_score: float         # 0-100
    fundamentals: FundamentalScore
    halal: HalalResult | None
    sentiment: SentimentResult
    technicals: TechnicalResult
    entry_price: float
    stop_loss: float
    target_price: float
    action: str                    # "BUY" / "WATCH" / "AVOID"


@dataclass
class CorrelationCheck:
    """Output of Layer 7 per indicator pair."""
    pair_name: str
    current_correlation: float
    avg_12mo_correlation: float
    optimal_lag_months: int
    is_healthy: bool               # correlation > 0.5
    commentary: str


@dataclass
class PipelineResult:
    """Top-level output of the entire pipeline."""
    world_view: WorldView
    industry_view: IndustryView
    stock_candidates: list[StockCandidate]
    correlation_checks: list[CorrelationCheck]
    run_timestamp: str
