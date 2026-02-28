#!/usr/bin/env python3
"""
Halal Stock Screener - CLI Entry Point

Screens stocks and ETFs for Shariah (halal) compliance using the AAOIFI standard.

Usage:
    python halal_screen.py AAPL                  # Screen single ticker
    python halal_screen.py AAPL MSFT GOOGL       # Screen multiple tickers
    python halal_screen.py "apple"               # Name search -> pick -> screen
    python halal_screen.py SPY                   # Auto deep-scan unknown ETF
    python halal_screen.py SPUS --deep-scan      # Force deep-scan known Shariah ETF
"""

import argparse
import os
import sys

import halal_config as cfg
from halal_config import Colors, NoColors
from halal_fetcher import fetch_stock_data, search_by_name
from halal_analyzer import screen, ScreeningResult


# ---------------------------------------------------------------------------
# Windows ANSI support
# ---------------------------------------------------------------------------

def _enable_windows_ansi():
    """Enable ANSI escape codes on Windows 10+ terminals."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        # STD_OUTPUT_HANDLE = -11
        handle = kernel32.GetStdHandle(-11)
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        mode = ctypes.c_ulong()
        kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def _format_market_cap(mcap: float | None) -> str:
    if mcap is None:
        return "N/A"
    if mcap >= 1e12:
        return f"${mcap / 1e12:,.1f}T"
    if mcap >= 1e9:
        return f"${mcap / 1e9:,.1f}B"
    if mcap >= 1e6:
        return f"${mcap / 1e6:,.1f}M"
    return f"${mcap:,.0f}"


def _verdict_color(verdict: str, c) -> str:
    if verdict == cfg.VERDICT_HALAL:
        return f"{c.BOLD}{c.GREEN}{verdict}{c.RESET}"
    if verdict == cfg.VERDICT_NOT_HALAL:
        return f"{c.BOLD}{c.RED}{verdict}{c.RESET}"
    if verdict == cfg.VERDICT_DOUBTFUL:
        return f"{c.BOLD}{c.YELLOW}{verdict}{c.RESET}"
    return f"{c.BOLD}{c.YELLOW}{verdict}{c.RESET}"


def _criterion_status(passed: bool | None, c) -> str:
    if passed is True:
        return f"{c.GREEN}PASS{c.RESET}"
    if passed is False:
        return f"{c.RED}FAIL{c.RESET}"
    return f"{c.YELLOW}N/A{c.RESET}"


def print_result(result: ScreeningResult, c):
    """Print a formatted screening result to console."""
    width = 64
    sep = "=" * width
    thin_sep = "-" * (width - 4)

    print()
    print(f"  {c.BOLD}{sep}{c.RESET}")
    print()

    # Header
    display_name = result.name or result.ticker
    print(f"  {c.BOLD}{display_name} ({result.ticker}){c.RESET}")

    if result.is_etf:
        print(f"  {c.DIM}Type: ETF{c.RESET}")
    else:
        sector_str = result.sector or "N/A"
        industry_str = result.industry or "N/A"
        print(f"  Sector: {sector_str} | Industry: {industry_str}")
        print(f"  Market Cap: {_format_market_cap(result.market_cap)}")

    print()
    print(f"  {c.DIM}{thin_sep}{c.RESET}")
    print()

    # Criteria (only for stocks, not ETFs with no criteria)
    if result.criteria:
        for i, cr in enumerate(result.criteria, 1):
            status = _criterion_status(cr.passed, c)
            # Pad the criterion name with dots
            label = f"  {i}. {cr.name} "
            dots = "." * (width - len(label) - 8)
            print(f"{label}{c.DIM}{dots}{c.RESET} {status}")
            print(f"     {c.DIM}{cr.detail}{c.RESET}")
            print()

        print(f"  {c.DIM}{thin_sep}{c.RESET}")
        print()

    # Verdict
    print(f"  VERDICT:  {_verdict_color(result.verdict, c)}")

    # Purification
    if result.purification_ratio is not None:
        pct = result.purification_ratio * 100
        print(f"  {c.CYAN}Purification: Donate {pct:.1f}% of dividends to charity{c.RESET}")

    # Notes
    for note in result.notes:
        print(f"  {c.YELLOW}Note: {note}{c.RESET}")

    print()
    print(f"  {c.BOLD}{sep}{c.RESET}")
    print()


def print_etf_result(result: ScreeningResult, c):
    """Print a formatted ETF holdings screening result to console."""
    width = 64
    sep = "=" * width
    thin_sep = "-" * (width - 4)

    print()
    print(f"  {c.BOLD}{sep}{c.RESET}")
    print()

    # Header
    display_name = result.name or result.ticker
    print(f"  {c.BOLD}{display_name} ({result.ticker}){c.RESET}")

    coverage_str = f"{result.coverage_pct:.1f}%" if result.coverage_pct else "N/A"
    num_holdings = len(result.etf_holdings_results)
    print(f"  {c.DIM}Type: ETF | Holdings Coverage: {coverage_str} (top {num_holdings}){c.RESET}")

    print()
    print(f"  {c.DIM}{thin_sep}{c.RESET}")
    print()
    print(f"  {c.BOLD}Holdings Screening:{c.RESET}")
    print()

    # Holdings table
    for hr in result.etf_holdings_results:
        weight_str = f"{hr.weight * 100:.1f}%"
        # Truncate name to fit
        max_name_len = 30
        name_display = hr.name[:max_name_len]
        # Build line with dots
        left = f"    {hr.symbol:<6s} {weight_str:>5s}  {name_display} "
        dots_len = width - len(left) - len(hr.verdict) - 2
        dots = "." * max(dots_len, 2)
        verdict_colored = _verdict_color(hr.verdict, c)
        print(f"{left}{c.DIM}{dots}{c.RESET} {verdict_colored}")

    print()

    # Summary counts
    halal_count = sum(1 for hr in result.etf_holdings_results if hr.verdict == cfg.VERDICT_HALAL)
    not_halal_count = sum(1 for hr in result.etf_holdings_results if hr.verdict == cfg.VERDICT_NOT_HALAL)
    doubtful_count = sum(1 for hr in result.etf_holdings_results if hr.verdict in (cfg.VERDICT_DOUBTFUL, cfg.VERDICT_INSUFFICIENT))

    compliance_str = f"{result.compliance_score * 100:.1f}%" if result.compliance_score is not None else "N/A"

    print(f"  {c.GREEN}Halal: {halal_count}/{num_holdings} holdings ({compliance_str} of screened weight){c.RESET}")
    if not_halal_count:
        print(f"  {c.RED}Not Halal: {not_halal_count}/{num_holdings}{c.RESET}", end="")
    else:
        print(f"  Not Halal: {not_halal_count}/{num_holdings}", end="")
    if doubtful_count:
        print(f" {c.DIM}|{c.RESET} {c.YELLOW}Doubtful: {doubtful_count}/{num_holdings}{c.RESET}")
    else:
        print(f" {c.DIM}|{c.RESET} Doubtful: {doubtful_count}/{num_holdings}")

    print()
    print(f"  {c.DIM}{thin_sep}{c.RESET}")
    print()

    # Verdict
    print(f"  VERDICT:  {_verdict_color(result.verdict, c)}")

    # Purification
    if result.purification_ratio is not None:
        pct = result.purification_ratio * 100
        print(f"  {c.CYAN}Purification: Donate {pct:.1f}% of dividends to charity{c.RESET}")

    # Notes
    for note in result.notes:
        print(f"  {c.YELLOW}Note: {note}{c.RESET}")

    print()
    print(f"  {c.BOLD}{sep}{c.RESET}")
    print()


# ---------------------------------------------------------------------------
# Interactive name search
# ---------------------------------------------------------------------------

def interactive_search(query: str, c) -> str | None:
    """Search by name, present results, let user pick. Returns ticker or None."""
    print(f"\n  {c.DIM}Searching for '{query}'...{c.RESET}\n")
    results = search_by_name(query)

    if not results:
        print(f"  {c.RED}No results found for '{query}'{c.RESET}")
        return None

    print(f"  {c.BOLD}Search Results:{c.RESET}\n")
    for i, r in enumerate(results, 1):
        type_tag = f"[{r.quote_type}]" if r.quote_type else ""
        print(f"    {c.BOLD}{i}.{c.RESET} {r.symbol:8s}  {r.name}  {c.DIM}{r.exchange} {type_tag}{c.RESET}")
    print()

    try:
        choice = input(f"  Select a number (1-{len(results)}) or 'q' to skip: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None

    if choice.lower() == "q":
        return None

    try:
        idx = int(choice) - 1
        if 0 <= idx < len(results):
            return results[idx].symbol
    except ValueError:
        pass

    print(f"  {c.RED}Invalid selection{c.RESET}")
    return None


# ---------------------------------------------------------------------------
# Ticker vs name detection
# ---------------------------------------------------------------------------

def _is_ticker(arg: str) -> bool:
    """Heuristic: all-uppercase, 1-5 chars, letters/dots only -> ticker."""
    clean = arg.replace(".", "").replace("-", "")
    return len(arg) <= 6 and clean.isalpha() and arg == arg.upper()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    _enable_windows_ansi()

    parser = argparse.ArgumentParser(
        description="Halal Stock Screener - AAOIFI Shariah compliance screening",
        epilog="Examples: halal_screen.py AAPL  |  halal_screen.py AAPL MSFT  |  halal_screen.py \"apple\"",
    )
    parser.add_argument(
        "tickers", nargs="+",
        help="Stock tickers (e.g., AAPL MSFT) or company names to search (e.g., \"apple\")",
    )
    parser.add_argument(
        "--no-color", action="store_true",
        help="Disable colored output",
    )
    parser.add_argument(
        "--deep-scan", action="store_true",
        help="Force deep-scan of ETF holdings (even for known Shariah ETFs)",
    )
    args = parser.parse_args()

    c = NoColors if args.no_color else Colors

    # Banner
    print()
    print(f"  {c.BOLD}{'=' * 64}{c.RESET}")
    print(f"  {c.BOLD}  HALAL STOCK SCREENER{c.RESET}")
    print(f"  {c.BOLD}{'=' * 64}{c.RESET}")

    tickers_to_screen = []

    for arg in args.tickers:
        if _is_ticker(arg):
            tickers_to_screen.append(arg.upper())
        else:
            # Name search with interactive picker
            picked = interactive_search(arg, c)
            if picked:
                tickers_to_screen.append(picked)

    if not tickers_to_screen:
        print(f"\n  {c.RED}No tickers to screen.{c.RESET}\n")
        sys.exit(1)

    for ticker in tickers_to_screen:
        print(f"\n  {c.DIM}Fetching data for {ticker}...{c.RESET}")
        data = fetch_stock_data(ticker)

        if not data.name and not data.sector:
            print(f"\n  {c.RED}Could not fetch data for '{ticker}'. "
                  f"Check the ticker symbol.{c.RESET}\n")
            continue

        result = screen(data, deep_scan=args.deep_scan)

        if result.etf_holdings_results:
            print_etf_result(result, c)
        else:
            print_result(result, c)


if __name__ == "__main__":
    main()
