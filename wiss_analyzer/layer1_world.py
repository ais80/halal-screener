"""
WISS - Layer 1: World View

Fetches macro indicators across US, EU, UK, China and determines
regional + global stance. Wraps existing parent data_fetchers and analysis modules.
"""

import logging
import sys
from datetime import datetime
from pathlib import Path

# Ensure parent Tool/ directory is importable (idempotent guard)
_PARENT_DIR = str(Path(__file__).resolve().parent.parent)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)

import data_fetchers
import analysis as parent_analysis

from .models import WorldView

logger = logging.getLogger(__name__)


def _extract_latest_value(datasets: dict, dataset_key: str, column: str) -> float | None:
    """Safely extract the latest value from a dataset column."""
    df = datasets.get(dataset_key)
    if df is None or column not in df.columns:
        return None
    series = df[column].dropna()
    if series.empty:
        return None
    return float(series.iloc[-1])


def _detect_direction(datasets: dict, dataset_key: str, column: str) -> str:
    """Detect if a series is rising, falling, or flat based on recent values."""
    df = datasets.get(dataset_key)
    if df is None or column not in df.columns:
        return "flat"
    series = df[column].dropna()
    if len(series) < 2:
        return "flat"
    last = float(series.iloc[-1])
    prev = float(series.iloc[-2])
    if last > prev * 1.01:
        return "rising"
    elif last < prev * 0.99:
        return "falling"
    return "flat"


def run_layer1(
    offline: bool = False,
    ism_mfg_path: str | None = None,
    ism_svc_path: str | None = None,
) -> WorldView:
    """
    Execute Layer 1: World View analysis.

    1. Fetch all macro data via parent data_fetchers.fetch_all()
    2. Parse ISM PDFs if provided, load cached ISM data
    3. Run parent analysis.analyze_all() for region stances
    4. Extract key values for downstream layers (CSI, Building Permits)
    5. Return WorldView dataclass
    """
    logger.info("=" * 60)
    logger.info("LAYER 1: World View — Leading Indicators")
    logger.info("=" * 60)

    # 1. Fetch macro data
    datasets = data_fetchers.fetch_all(offline=offline)
    if not datasets:
        logger.error("No macro data available")
        datasets = {}

    logger.info("Loaded %d datasets: %s", len(datasets), list(datasets.keys()))

    # 2. Process ISM reports
    ism_data = {"manufacturing": [], "services": []}

    for pdf_path, type_hint in [(ism_mfg_path, "manufacturing"), (ism_svc_path, "services")]:
        if pdf_path:
            try:
                report = data_fetchers.fetch_ism_data(pdf_path, type_hint=type_hint)
                logger.info(
                    "  ISM %s: PMI=%.1f%%, %d growth, %d contraction",
                    type_hint, report.get("headline_pmi", 0),
                    len(report.get("growth_industries", [])),
                    len(report.get("contraction_industries", [])),
                )
            except Exception as e:
                logger.error("ISM %s extraction failed: %s", type_hint, e)

    # Load all cached ISM data
    for report_type in ["manufacturing", "services"]:
        cached = data_fetchers.load_all_ism_from_cache(report_type)
        if cached:
            ism_data[report_type] = cached
            logger.info("  Loaded %d cached %s ISM report(s)", len(cached), report_type)

    # 3. Run macro analysis
    analysis_result = parent_analysis.analyze_all(datasets)

    region_stances = analysis_result.get("regions", {})
    g = analysis_result.get("global", {})
    global_stance = g.get("stance", "NEUTRAL")
    global_headline = g.get("headline", "")

    # Compute global score for composite scoring
    score_map = {"BULLISH": 1.0, "NEUTRAL": 0.0, "BEARISH": -1.0}
    global_score = score_map.get(global_stance, 0.0)

    # 4. Extract specific values for downstream layers
    csi_value = _extract_latest_value(datasets, "us", "UoM Consumer Sentiment")
    permits_direction = _detect_direction(datasets, "us", "Building Permits")

    # Get latest ISM reports
    ism_mfg_latest = ism_data["manufacturing"][-1] if ism_data["manufacturing"] else None
    ism_svc_latest = ism_data["services"][-1] if ism_data["services"] else None

    # Log summary
    logger.info("-" * 40)
    logger.info("  Global Stance: %s (%s)", global_stance, global_headline)
    for name, rs in region_stances.items():
        logger.info("  %s: %s - %s", name, rs.stance, rs.headline)
    if csi_value is not None:
        logger.info("  UoM CSI: %.1f", csi_value)
    logger.info("  Building Permits: %s", permits_direction)

    return WorldView(
        region_stances=region_stances,
        global_stance=global_stance,
        global_score=global_score,
        global_headline=global_headline,
        datasets=datasets,
        ism_mfg=ism_mfg_latest,
        ism_svc=ism_svc_latest,
        ism_all=ism_data,
        csi_value=csi_value,
        building_permits_direction=permits_direction,
        timestamp=datetime.now().isoformat(),
    )
