"""
SABR World Economic View - Main Runner

Usage:
    python run.py                           # Full fetch from APIs + generate outputs
    python run.py --offline                 # Re-generate from cached data (no API calls)
    python run.py --ism-mfg "mfg.pdf"      # Extract ISM Manufacturing report
    python run.py --ism-svc "svc.pdf"       # Extract ISM Services report
    python run.py --ism-mfg "m.pdf" --ism-svc "s.pdf"  # Both reports
    python run.py --skip-halal              # Skip halal screening of S&P 500
"""

import argparse
import logging
import sys

# Setup logging before imports that use it
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def _process_ism_reports(args) -> dict:
    """
    Process ISM PDF reports (if provided) and load all cached ISM data.

    Returns dict: {"manufacturing": [list of report dicts], "services": [...]}
    """
    from data_fetchers import fetch_ism_data, load_all_ism_from_cache

    ism_data = {"manufacturing": [], "services": []}

    # Parse new PDFs if provided
    for arg_name, type_hint in [("ism_mfg", "manufacturing"), ("ism_svc", "services")]:
        pdf_path = getattr(args, arg_name, None)
        if pdf_path:
            try:
                report = fetch_ism_data(pdf_path, type_hint=type_hint)
                logger.info(
                    "  ISM %s: PMI=%.1f%%, %d growth, %d contraction",
                    type_hint.capitalize(),
                    report.get("headline_pmi", 0),
                    len(report.get("growth_industries", [])),
                    len(report.get("contraction_industries", [])),
                )
            except FileNotFoundError as e:
                logger.error("ISM PDF not found: %s", e)
            except ValueError as e:
                logger.error("ISM extraction failed: %s", e)
            except Exception as e:
                logger.error("ISM extraction error: %s", e)

    # Load ALL cached ISM data (includes newly cached + previously cached)
    for report_type in ["manufacturing", "services"]:
        cached = load_all_ism_from_cache(report_type)
        if cached:
            ism_data[report_type] = cached
            logger.info(
                "  Loaded %d cached %s ISM report(s)",
                len(cached), report_type,
            )

    return ism_data


def _screen_halal_universe(offline: bool = False) -> list[dict]:
    """
    Fetch S&P 500 universe and screen each stock for halal compliance.

    Returns list of dicts with screening results, sorted by market cap descending.
    """
    import json
    import time
    from datetime import datetime, timedelta
    from pathlib import Path

    import config
    from halal_fetcher import fetch_stock_data
    from halal_analyzer import screen_stock

    # Check cache first
    cache_path = config.HALAL_CACHE_FILE
    if cache_path.exists():
        try:
            with open(cache_path) as f:
                cached = json.load(f)
            cached_at = datetime.fromisoformat(cached.get("cached_at", "2000-01-01"))
            ttl = timedelta(hours=config.HALAL_CACHE_TTL_HOURS)
            if datetime.now() - cached_at < ttl or offline:
                results = cached.get("results", [])
                logger.info("  Loaded %d halal results from cache (%s)",
                            len(results), cached_at.strftime("%Y-%m-%d %H:%M"))
                return results
        except (json.JSONDecodeError, KeyError, ValueError):
            pass

    if offline:
        logger.warning("  Offline mode with no cached halal data — skipping")
        return []

    # Fetch S&P 500 universe
    from wiss_analyzer.universe import fetch_sp500_constituents
    universe = fetch_sp500_constituents(offline=False)
    tickers = universe["Symbol"].tolist()
    logger.info("  Universe: %d stocks to screen", len(tickers))

    # Screen each stock
    results = []
    halal_count = 0
    not_halal_count = 0
    doubtful_count = 0

    for i, ticker in enumerate(tickers, 1):
        if i % config.HALAL_PROGRESS_INTERVAL == 0 or i == 1:
            logger.info("  Screening %d/%d (%s)...", i, len(tickers), ticker)

        try:
            stock_data = fetch_stock_data(ticker)
            result = screen_stock(stock_data)

            # Extract ratio values from criteria
            debt_ratio = None
            liquid_ratio = None
            haram_ratio = None
            for cr in result.criteria:
                if "Debt" in cr.name and cr.value is not None:
                    debt_ratio = cr.value
                elif "Liquid" in cr.name and cr.value is not None:
                    liquid_ratio = cr.value
                elif "Haram" in cr.name and cr.value is not None:
                    haram_ratio = cr.value

            results.append({
                "ticker": ticker,
                "name": result.name,
                "sector": result.sector,
                "industry": result.industry,
                "verdict": result.verdict,
                "purification_ratio": result.purification_ratio,
                "debt_ratio": debt_ratio,
                "liquid_ratio": liquid_ratio,
                "haram_income_ratio": haram_ratio,
                "market_cap": result.market_cap,
            })

            if result.verdict == "HALAL":
                halal_count += 1
            elif result.verdict == "NOT HALAL":
                not_halal_count += 1
            else:
                doubtful_count += 1

        except Exception as e:
            logger.debug("  Error screening %s: %s", ticker, e)
            results.append({
                "ticker": ticker, "name": "", "sector": "", "industry": "",
                "verdict": "INSUFFICIENT DATA", "purification_ratio": None,
                "debt_ratio": None, "liquid_ratio": None,
                "haram_income_ratio": None, "market_cap": None,
            })
            doubtful_count += 1

        if i < len(tickers):
            time.sleep(config.HALAL_YFINANCE_DELAY)

    logger.info("-" * 40)
    logger.info("  HALAL: %d  |  NOT HALAL: %d  |  DOUBTFUL: %d",
                halal_count, not_halal_count, doubtful_count)

    # Save to cache
    try:
        config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with open(cache_path, "w") as f:
            json.dump({
                "cached_at": datetime.now().isoformat(),
                "results": results,
            }, f, indent=2, default=str)
        logger.info("  Cached halal results to %s", cache_path.name)
    except Exception as e:
        logger.warning("  Could not cache halal results: %s", e)

    return results


def main():
    parser = argparse.ArgumentParser(description="SABR World Economic View Tool")
    parser.add_argument("--offline", action="store_true",
                        help="Re-generate outputs from cached data (no API calls)")
    parser.add_argument("--ism-mfg", metavar="PDF_PATH",
                        help="Path to ISM Manufacturing Report on Business PDF")
    parser.add_argument("--ism-svc", metavar="PDF_PATH",
                        help="Path to ISM Services Report on Business PDF")
    parser.add_argument("--skip-halal", action="store_true",
                        help="Skip halal screening of S&P 500 universe")
    args = parser.parse_args()

    # Import after logging setup
    import config
    from data_fetchers import fetch_all
    from analysis import analyze_all
    from excel_writer import write_workbook
    from dashboard import generate_dashboard

    # Validate API key if online
    if not args.offline and config.FRED_API_KEY == "YOUR_FRED_API_KEY_HERE":
        logger.error(
            "FRED API key not set! Edit config.py or set FRED_API_KEY environment variable.\n"
            "Get a free key at: https://fred.stlouisfed.org/ -> My Account -> API Keys"
        )
        sys.exit(1)

    # Ensure output dirs exist
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Step 1: Fetch data
    logger.info("=" * 60)
    if args.offline:
        logger.info("OFFLINE MODE - loading from cache")
    else:
        logger.info("ONLINE MODE - fetching from APIs")
    logger.info("=" * 60)

    datasets = fetch_all(offline=args.offline)

    if not datasets:
        logger.error("No data available. Cannot generate outputs.")
        sys.exit(1)

    logger.info("Loaded %d datasets: %s", len(datasets), list(datasets.keys()))

    # Step 1.5: Process ISM reports (new PDFs + cached)
    logger.info("-" * 60)
    logger.info("Processing ISM industry rankings...")
    ism_data = _process_ism_reports(args)

    ism_total = len(ism_data.get("manufacturing", [])) + len(ism_data.get("services", []))
    if ism_total > 0:
        logger.info("  Total ISM reports available: %d", ism_total)
    else:
        logger.info("  No ISM data available (use --ism-mfg / --ism-svc to add)")

    # Step 2: Analyze
    logger.info("-" * 60)
    logger.info("Running analysis...")
    analysis = analyze_all(datasets)

    # Step 2.5: Halal Screening (S&P 500 universe)
    halal_results = []
    if args.skip_halal:
        logger.info("-" * 60)
        logger.info("Halal screening — SKIPPED (--skip-halal)")
    else:
        logger.info("-" * 60)
        logger.info("Running halal screening on S&P 500 universe...")
        halal_results = _screen_halal_universe(offline=args.offline)

    # Step 3: Write outputs
    logger.info("-" * 60)
    excel_path = write_workbook(datasets, analysis, ism_data=ism_data,
                                halal_results=halal_results)
    html_path = generate_dashboard(datasets, analysis, halal_results=halal_results)

    # Step 4: Console summary
    logger.info("=" * 60)
    logger.info("SABR WORLD ECONOMIC VIEW - SUMMARY")
    logger.info("=" * 60)

    g = analysis.get("global", {})
    logger.info("  GLOBAL STANCE: %s  (%s)", g.get("stance", "N/A"), g.get("headline", ""))
    logger.info("")

    for region_name in ["US", "EU", "UK", "China"]:
        rs = analysis.get("regions", {}).get(region_name)
        if rs:
            logger.info("  %s: %s - %s", rs.region.ljust(6), rs.stance.ljust(8), rs.headline)
            for ind in rs.indicators:
                arrow = {"rising": "+", "falling": "-", "flat": "="}.get(ind.direction, "?")
                val = f"{ind.latest_value:.2f}" if ind.latest_value is not None else "N/A"
                logger.info("    [%s] %s  %s  (%s)", arrow, ind.name.ljust(30), val, ind.threshold_note)
            logger.info("")

    # ISM summary
    for report_type in ["manufacturing", "services"]:
        reports = ism_data.get(report_type, [])
        if reports:
            latest = reports[-1]
            logger.info(
                "  ISM %s (latest): PMI=%.1f%%, %d growth, %d contraction, %d no change",
                report_type.capitalize(),
                latest.get("headline_pmi", 0),
                len(latest.get("growth_industries", [])),
                len(latest.get("contraction_industries", [])),
                sum(1 for v in latest.get("rankings", {}).values() if v == 0),
            )

    # Halal screening summary
    if halal_results:
        h_halal = [r for r in halal_results if r["verdict"] == "HALAL"]
        h_not = sum(1 for r in halal_results if r["verdict"] == "NOT HALAL")
        h_doubt = len(halal_results) - len(h_halal) - h_not
        logger.info("")
        logger.info("  HALAL SCREENING: %d screened | %d Halal | %d Not Halal | %d Doubtful",
                     len(halal_results), len(h_halal), h_not, h_doubt)
        # Show top halal stocks by market cap
        top_halal = sorted(h_halal, key=lambda r: r.get("market_cap") or 0, reverse=True)
        if top_halal:
            shown = [r["ticker"] for r in top_halal[:15]]
            extra = len(top_halal) - len(shown)
            ticker_str = ", ".join(shown)
            if extra > 0:
                ticker_str += f" (+{extra} more)"
            logger.info("  Top Halal: %s", ticker_str)

    logger.info("-" * 60)
    logger.info("  Excel: %s", excel_path)
    logger.info("  HTML:  %s", html_path)
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
