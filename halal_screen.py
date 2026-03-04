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
import sys

import halal_config as cfg
from halal_config import Colors, NoColors
from halal_fetcher import fetch_stock_data, search_by_name
from halal_analyzer import screen, ScreeningResult, _fmt as fmt_dollars


# ---------------------------------------------------------------------------
# Windows ANSI support
# ---------------------------------------------------------------------------

def _enable_windows_ansi() -> bool:
    """Enable ANSI escape codes on Windows 10+ terminals. Returns True on success."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        # STD_OUTPUT_HANDLE = -11
        handle = kernel32.GetStdHandle(-11)
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        mode = ctypes.c_ulong()
        kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def _print_wrapped(text: str, width: int, indent: int = 5,
                    color: str = "", reset: str = ""):
    """Word-wrap text to fit within width, with left indent."""
    max_line = max(width - indent, 20)
    words = text.split()
    line = ""
    prefix = " " * indent

    for word in words:
        # If a single word exceeds max_line, print it on its own line
        if len(word) > max_line:
            if line:
                print(f"{prefix}{color}{line}{reset}")
                line = ""
            print(f"{prefix}{color}{word}{reset}")
        elif line and len(line) + 1 + len(word) > max_line:
            print(f"{prefix}{color}{line}{reset}")
            line = word
        elif line:
            line += " " + word
        else:
            line = word
    if line:
        print(f"{prefix}{color}{line}{reset}")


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
        print(f"  Market Cap: {fmt_dollars(result.market_cap)}")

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
            # Word-wrap the detail commentary within the display width
            _print_wrapped(cr.detail, width, indent=5, color=c.DIM, reset=c.RESET)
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

    coverage_str = f"{result.coverage_pct:.1f}%" if result.coverage_pct is not None else "N/A"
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
        # Truncate name to fit - adjust for longer verdicts
        verdict_len = len(hr.verdict)
        max_name_len = max(width - 28 - verdict_len, 10)
        name_display = hr.name[:max_name_len]
        # Build line with dots
        left = f"    {hr.symbol:<6s} {weight_str:>5s}  {name_display} "
        dots_len = width - len(left) - verdict_len - 2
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
    return 1 <= len(arg) <= 5 and clean.isalpha() and arg == arg.upper()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _ask_etf_scan_mode(ticker: str, name: str, c) -> str | None:
    """Ask user whether to screen top 10 or all holdings for an ETF/fund.

    Returns "top10", "all", or None to skip.
    """
    print()
    print(f"  {c.BOLD}{name or ticker} is an ETF / Fund.{c.RESET}")
    print()
    print(f"    {c.BOLD}1.{c.RESET} Screen top 10 holdings (fast, ~30 seconds)")
    print(f"    {c.BOLD}2.{c.RESET} Screen ALL holdings (thorough, may take several minutes)")
    print(f"    {c.BOLD}q.{c.RESET} Skip")
    print()

    try:
        choice = input(f"  Select (1/2/q): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return None

    if choice in ("1", "top10", "top"):
        return "top10"
    if choice in ("2", "all", "full"):
        return "all"
    if choice in ("q", "quit", "skip"):
        return None

    # Default to top 10
    return "top10"


def _screen_tickers(tickers_to_screen: list[str], c, deep_scan: bool = False):
    """Fetch and screen a list of tickers, printing results."""
    for ticker in tickers_to_screen:
        print(f"\n  {c.DIM}Fetching data for {ticker}...{c.RESET}")
        data = fetch_stock_data(ticker)

        if not data.name and not data.sector:
            print(f"\n  {c.RED}Could not fetch data for '{ticker}'. "
                  f"Check the ticker symbol.{c.RESET}\n")
            continue

        # ETF/Fund detected — ask user for scan mode
        if data.is_etf:
            scan_mode = _ask_etf_scan_mode(ticker, data.name, c)
            if scan_mode is None:
                print(f"  {c.DIM}Skipping {ticker}{c.RESET}")
                continue

            from halal_analyzer import screen_etf_holdings, ScreeningResult as _SR
            from halal_fetcher import (
                _fetch_holdings_yfinance, fetch_etf_holdings,
            )

            if scan_mode == "top10":
                print(f"\n  {c.DIM}Screening top 10 holdings...{c.RESET}")
                # Use yfinance top holdings only (~10)
                holdings = _fetch_holdings_yfinance(ticker.upper())
                if not holdings:
                    print(f"  {c.RED}Could not fetch holdings for {ticker}{c.RESET}")
                    continue
                # Run the holdings screener with just these holdings
                result = screen_etf_holdings(ticker, etf_data=data,
                                              holdings_override=holdings)
            else:
                print(f"\n  {c.DIM}Screening ALL holdings (this may take a while)...{c.RESET}")
                result = screen_etf_holdings(ticker, etf_data=data)

            print_etf_result(result, c)
            continue

        result = screen(data, deep_scan=deep_scan)

        if result.etf_holdings_results:
            print_etf_result(result, c)
        else:
            print_result(result, c)


def _print_banner(c):
    print()
    print(f"  {c.BOLD}{'=' * 64}{c.RESET}")
    print(f"  {c.BOLD}  HALAL STOCK SCREENER{c.RESET}")
    print(f"  {c.BOLD}{'=' * 64}{c.RESET}")


def interactive_mode(c):
    """Interactive loop: prompt for tickers, screen them, repeat."""
    _print_banner(c)
    print()
    print(f"  Enter ticker(s) or a company name to screen.")
    print(f"  Separate multiple tickers with spaces (e.g. AAPL MSFT GOOGL).")
    print(f"  Type {c.BOLD}q{c.RESET} or {c.BOLD}exit{c.RESET} to quit.\n")

    while True:
        try:
            raw = input(f"  {c.CYAN}>{c.RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not raw:
            continue
        if raw.lower() in ("q", "quit", "exit"):
            break

        deep_scan = False
        if "--deep-scan" in raw:
            deep_scan = True
            raw = raw.replace("--deep-scan", "").strip()

        parts = raw.split()
        tickers_to_screen = []

        for arg in parts:
            if _is_ticker(arg):
                tickers_to_screen.append(arg.upper())
            else:
                picked = interactive_search(arg, c)
                if picked:
                    tickers_to_screen.append(picked)

        if tickers_to_screen:
            _screen_tickers(tickers_to_screen, c, deep_scan=deep_scan)

        print()


def main():
    parser = argparse.ArgumentParser(
        description="Halal Stock Screener - AAOIFI Shariah compliance screening",
        epilog="Examples: halal_screen.py AAPL  |  halal_screen.py AAPL MSFT  |  halal_screen.py \"apple\"",
    )
    parser.add_argument(
        "tickers", nargs="*",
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

    ansi_ok = _enable_windows_ansi()
    c = NoColors if args.no_color or not ansi_ok else Colors

    # No tickers provided -> interactive mode
    if not args.tickers:
        interactive_mode(c)
        return

    # CLI mode: process tickers from arguments
    _print_banner(c)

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

    _screen_tickers(tickers_to_screen, c, deep_scan=args.deep_scan)


if __name__ == "__main__":
    main()
