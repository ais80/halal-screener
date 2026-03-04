"""
WISS - Console Output

Formatted console summary of pipeline results.
"""

import logging

from .models import PipelineResult

logger = logging.getLogger(__name__)


def print_summary(result: PipelineResult, top_n: int = 10) -> None:
    """Print formatted console summary of WISS analysis results."""
    w = result.world_view
    ind = result.industry_view
    stocks = result.stock_candidates
    corrs = result.correlation_checks

    print()
    print("=" * 72)
    print("  WISS INVESTMENT ANALYSIS — SUMMARY")
    print("=" * 72)

    # Global stance
    print()
    print(f"  GLOBAL STANCE: {w.global_stance}  ({w.global_headline})")
    print()

    # Region stances
    for name, rs in w.region_stances.items():
        print(f"  {name:>6}: {rs.stance:<10} {rs.headline}")
    print()

    # Sector rankings
    print("-" * 72)
    print("  SECTOR RANKINGS")
    print("-" * 72)

    if ind.target_sectors:
        print(f"  Target (BUY):  {', '.join(ind.target_sectors)}")
    if ind.avoid_sectors:
        print(f"  Avoid:         {', '.join(ind.avoid_sectors)}")
    print()

    for sr in ind.sector_rankings:
        signals = f"  [{', '.join(sr.macro_signals)}]" if sr.macro_signals else ""
        print(f"  {sr.category:>18}: {sr.gics_sector:<28} (score={sr.ism_score:+.1f}){signals}")
    print()

    # Top stock picks
    if stocks:
        print("-" * 72)
        print(f"  TOP {min(top_n, len(stocks))} STOCK PICKS")
        print("-" * 72)

        # Header
        print(
            f"  {'Rank':>4} | {'Ticker':<6} | {'Company':<22} | {'Sector':<18} | "
            f"{'Halal':<6} | {'Entry':>8} | {'Stop':>8} | {'Target':>8} | {'Score':>5}"
        )
        print(f"  {'—'*4}-+-{'—'*6}-+-{'—'*22}-+-{'—'*18}-+-{'—'*6}-+-{'—'*8}-+-{'—'*8}-+-{'—'*8}-+-{'—'*5}")

        for i, sc in enumerate(stocks[:top_n], 1):
            halal_str = "YES" if (sc.halal and sc.halal.verdict == "HALAL") else \
                        "DOUBT" if (sc.halal and sc.halal.verdict == "DOUBTFUL") else \
                        "N/A" if sc.halal is None else "NO"
            entry_str = f"${sc.entry_price:,.0f}" if sc.entry_price else "N/A"
            stop_str = f"${sc.stop_loss:,.0f}" if sc.stop_loss else "N/A"
            target_str = f"${sc.target_price:,.0f}" if sc.target_price else "N/A"

            print(
                f"  {i:>4} | {sc.ticker:<6} | {sc.name[:22]:<22} | {sc.sector[:18]:<18} | "
                f"{halal_str:<6} | {entry_str:>8} | {stop_str:>8} | {target_str:>8} | {sc.composite_score:>5.0f}"
            )

            # Show warnings if any
            if sc.technicals.warnings:
                for warn in sc.technicals.warnings:
                    print(f"         {'':>6}   NOTE: {warn}")

            # Show catalysts
            if sc.sentiment.catalysts:
                for cat in sc.sentiment.catalysts:
                    print(f"         {'':>6}   CATALYST: {cat}")

        print()
        print(f"  Action key: BUY (score>={70}) | WATCH ({50}-{69}) | AVOID (<{50})")

    # Correlation health
    if corrs:
        print()
        print("-" * 72)
        print("  CORRELATION HEALTH CHECK")
        print("-" * 72)

        healthy = sum(1 for c in corrs if c.is_healthy)
        print(f"  Status: {healthy}/{len(corrs)} pairs healthy")
        print()

        for c in corrs:
            status = "OK" if c.is_healthy else "WARNING"
            print(f"  [{status:>7}] {c.pair_name}")
            print(f"           r={c.current_correlation:.2f}, avg={c.avg_12mo_correlation:.2f}, lag={c.optimal_lag_months}mo")
            if not c.is_healthy:
                print(f"           {c.commentary}")

    # Output files
    print()
    print("-" * 72)
    print(f"  Run timestamp: {result.run_timestamp}")
    print("=" * 72)
    print()
