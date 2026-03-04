"""
WISS End-to-End Investment Analysis Tool

Usage:
    python run.py                                    # Full pipeline
    python run.py --offline                          # Cached data only
    python run.py --ism-mfg "mfg.pdf"               # Include ISM Manufacturing PDF
    python run.py --ism-svc "svc.pdf"                # Include ISM Services PDF
    python run.py --universe stocks.csv              # Custom stock universe
    python run.py --skip-halal                       # Skip halal screening
    python run.py --top 20                           # Show top 20 results (default: 10)
    python run.py --sectors "Technology,Healthcare"  # Only screen specific sectors
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

# Ensure parent Tool/ directory is importable
_THIS_DIR = Path(__file__).resolve().parent
_PARENT_DIR = str(_THIS_DIR.parent)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def _build_candidates(world, industry, layer6_results, score_weights):
    """Wrapper for backward compatibility — delegates to scoring module."""
    from wiss_analyzer.scoring import build_candidates
    return build_candidates(world, industry, layer6_results, score_weights)


def main():
    parser = argparse.ArgumentParser(
        description="WISS End-to-End Investment Analysis Tool",
    )
    parser.add_argument("--offline", action="store_true",
                        help="Use cached data only (no API calls)")
    parser.add_argument("--ism-mfg", metavar="PDF",
                        help="Path to ISM Manufacturing Report PDF")
    parser.add_argument("--ism-svc", metavar="PDF",
                        help="Path to ISM Services Report PDF")
    parser.add_argument("--universe", metavar="CSV",
                        help="Custom stock universe CSV (columns: Symbol, Sector)")
    parser.add_argument("--skip-halal", action="store_true",
                        help="Skip halal screening layer")
    parser.add_argument("--top", type=int, default=10,
                        help="Number of top results to show (default: 10)")
    parser.add_argument("--sectors", metavar="LIST",
                        help='Comma-separated sectors to screen (e.g. "Technology,Healthcare")')
    parser.add_argument("--no-excel", action="store_true",
                        help="Skip Excel output generation")
    args = parser.parse_args()

    # Import after path setup
    import config as parent_config
    from wiss_analyzer import config as wiss_config
    from wiss_analyzer.layer1_world import run_layer1
    from wiss_analyzer.layer2_industry import run_layer2
    from wiss_analyzer.layer3_fundamentals import run_layer3
    from wiss_analyzer.layer4_halal import run_layer4
    from wiss_analyzer.layer5_sentiment import run_layer5
    from wiss_analyzer.layer6_technicals import run_layer6
    from wiss_analyzer.layer7_correlation import run_layer7
    from wiss_analyzer.universe import fetch_sp500_constituents, load_custom_universe
    from wiss_analyzer.console_output import print_summary
    from wiss_analyzer.excel_output import write_workbook
    from wiss_analyzer.models import PipelineResult

    # Validate FRED API key if online
    if not args.offline and parent_config.FRED_API_KEY == "YOUR_FRED_API_KEY_HERE":
        logger.error(
            "FRED API key not set! Edit config.py or set FRED_API_KEY env variable.\n"
            "Get a free key at: https://fred.stlouisfed.org/"
        )
        sys.exit(1)

    logger.info("=" * 72)
    logger.info("  WISS END-TO-END INVESTMENT ANALYSIS")
    logger.info("  Mode: %s", "OFFLINE" if args.offline else "ONLINE")
    logger.info("=" * 72)

    # ── Layer 1: World View ──
    world = run_layer1(
        offline=args.offline,
        ism_mfg_path=args.ism_mfg,
        ism_svc_path=args.ism_svc,
    )

    # ── Layer 2: Industry / Sector Analysis ──
    industry = run_layer2(world)

    # ── Stock Universe ──
    if args.universe:
        universe = load_custom_universe(args.universe)
        logger.info("Custom universe loaded: %d stocks", len(universe))
    else:
        universe = fetch_sp500_constituents(offline=args.offline)

    # Parse sector override
    sectors_override = None
    if args.sectors:
        sectors_override = [s.strip() for s in args.sectors.split(",")]

    # ── Layer 3: Fundamental Screening ──
    fundamentals = run_layer3(industry, universe, sectors_override=sectors_override)

    # Filter to passed stocks only for downstream layers
    passing_funds = [f for f in fundamentals if f.passed]
    logger.info("Stocks passing fundamentals: %d", len(passing_funds))

    # ── Layer 4: Halal Screening ──
    if args.skip_halal:
        logger.info("=" * 60)
        logger.info("LAYER 4: Halal Screening — SKIPPED")
        logger.info("=" * 60)
        halal_results = [(f, None) for f in passing_funds]
    else:
        halal_results = run_layer4(passing_funds)

    # ── Layer 5: Sentiment & Catalysts ──
    sentiment_results = run_layer5(halal_results)

    # ── Layer 6: Technical Analysis ──
    tech_results = run_layer6(sentiment_results)

    # ── Composite Scoring ──
    logger.info("=" * 60)
    logger.info("Computing composite scores...")
    candidates = _build_candidates(world, industry, tech_results, wiss_config.SCORE_WEIGHTS)
    logger.info("Final candidates: %d", len(candidates))

    # ── Layer 7: Correlation Validation ──
    correlations = run_layer7(world)

    # ── Build pipeline result ──
    pipeline_result = PipelineResult(
        world_view=world,
        industry_view=industry,
        stock_candidates=candidates,
        correlation_checks=correlations,
        run_timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )

    # ── Output ──
    print_summary(pipeline_result, top_n=args.top)

    if not args.no_excel:
        excel_path = write_workbook(pipeline_result, top_n=args.top)
        logger.info("Excel: %s", excel_path)

    logger.info("Done.")


if __name__ == "__main__":
    main()
