"""
SABR Halal Stock Screener - Analyzer

AAOIFI-standard 4-criterion screening logic with verdict and purification ratio.
"""

import sys
import time
from dataclasses import dataclass, field
from typing import Optional

import halal_config as cfg
from halal_fetcher import StockData, EtfHolding, fetch_stock_data, fetch_etf_holdings


@dataclass
class CriterionResult:
    name: str
    passed: Optional[bool]  # True=pass, False=fail, None=insufficient data
    value: Optional[float]  # The computed ratio (0-1) or None
    threshold: Optional[float]  # The threshold it's compared against
    detail: str  # Human-readable explanation
    severity: str = "info"  # "pass", "fail", "warn", "info"


@dataclass
class ScreeningResult:
    ticker: str
    name: str
    verdict: str
    criteria: list[CriterionResult] = field(default_factory=list)
    is_etf: bool = False
    purification_ratio: Optional[float] = None
    notes: list[str] = field(default_factory=list)
    sector: str = ""
    industry: str = ""
    market_cap: Optional[float] = None
    etf_holdings_results: list["EtfHoldingResult"] = field(default_factory=list)
    coverage_pct: Optional[float] = None
    compliance_score: Optional[float] = None


@dataclass
class EtfHoldingResult:
    symbol: str
    name: str
    weight: float
    verdict: str
    purification_ratio: Optional[float] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fmt(value: float | None) -> str:
    """Format a dollar value for display (e.g. $61.5B, $350.2M)."""
    if value is None:
        return "N/A"
    sign = "-" if value < 0 else ""
    v = abs(value)
    if v >= 1e12:
        return f"{sign}${v / 1e12:,.1f}T"
    if v >= 1e9:
        return f"{sign}${v / 1e9:,.1f}B"
    if v >= 1e6:
        return f"{sign}${v / 1e6:,.1f}M"
    if v >= 1e3:
        return f"{sign}${v / 1e3:,.0f}K"
    return f"{sign}${v:,.0f}"


# ---------------------------------------------------------------------------
# Individual criterion functions
# ---------------------------------------------------------------------------

def _check_business_activity(data: StockData) -> CriterionResult:
    """Criterion 1: Business must not be in a prohibited industry."""
    name = "Business Activity"

    # Check prohibited industry (with ticker-level exemptions)
    if data.industry in cfg.PROHIBITED_INDUSTRIES:
        exemptions = cfg.INDUSTRY_EXEMPTIONS.get(data.industry, {})
        ticker_upper = data.ticker.upper() if data.ticker else ""
        reason = exemptions.get(ticker_upper)
        if reason is None:
            return CriterionResult(
                name=name, passed=False, value=None, threshold=None,
                detail=(
                    f"Industry '{data.industry}' is prohibited under AAOIFI. "
                    f"Core business involves interest-based lending, insurance "
                    f"(gharar), gambling, alcohol, tobacco, or weapons."
                ),
                severity="fail",
            )
        else:
            # Exempted ticker - use the configured reason
            return CriterionResult(
                name=name, passed=True, value=None, threshold=None,
                detail=(
                    f"Industry '{data.industry}' is normally prohibited, but "
                    f"{ticker_upper} is a {reason}. "
                    f"Screened on financial ratios instead."
                ),
                severity="pass",
            )

    # Check prohibited sector
    if data.sector in cfg.PROHIBITED_SECTORS:
        return CriterionResult(
            name=name, passed=False, value=None, threshold=None,
            detail=f"Sector '{data.sector}' is entirely prohibited under AAOIFI.",
            severity="fail",
        )

    # Check prohibited keywords in company name
    name_lower = (data.name or "").lower()
    for keyword in cfg.PROHIBITED_KEYWORDS:
        if keyword in name_lower:
            return CriterionResult(
                name=name, passed=False, value=None, threshold=None,
                detail=(
                    f"Company name contains '{keyword}', indicating involvement "
                    f"in a prohibited activity (alcohol, gambling, tobacco, "
                    f"cannabis, pork, or adult entertainment)."
                ),
                severity="fail",
            )

    # Check doubtful industries
    if data.industry in cfg.DOUBTFUL_INDUSTRIES:
        return CriterionResult(
            name=name, passed=None, value=None, threshold=None,
            detail=(
                f"Industry '{data.industry}' may involve prohibited revenue "
                f"streams (e.g. weapons, alcohol sales, haram ingredients). "
                f"Manual review of revenue breakdown recommended."
            ),
            severity="warn",
        )

    # Missing sector/industry data
    if not data.sector and not data.industry:
        return CriterionResult(
            name=name, passed=None, value=None, threshold=None,
            detail="No sector/industry classification available for this ticker.",
            severity="warn",
        )

    # Passed
    return CriterionResult(
        name=name, passed=True, value=None, threshold=None,
        detail=(
            f"{data.sector} > {data.industry}. "
            f"Not in any prohibited or doubtful category."
        ),
        severity="pass",
    )


def _check_debt_ratio(data: StockData) -> CriterionResult:
    """Criterion 2: Total Liabilities / Market Cap < 30%."""
    name = "Debt Ratio (Liabilities/MCap)"
    threshold_pct = cfg.DEBT_RATIO_THRESHOLD * 100

    if data.total_liabilities is None or data.market_cap is None or data.market_cap <= 0:
        missing = []
        if data.total_liabilities is None:
            missing.append("total liabilities")
        if data.market_cap is None or data.market_cap <= 0:
            missing.append("market cap")
        return CriterionResult(
            name=name, passed=None, value=None,
            threshold=cfg.DEBT_RATIO_THRESHOLD,
            detail=f"Cannot calculate - missing {' and '.join(missing)}.",
            severity="warn",
        )

    ratio = data.total_liabilities / data.market_cap
    passed = ratio < cfg.DEBT_RATIO_THRESHOLD
    pct = ratio * 100

    liab_str = _fmt(data.total_liabilities)
    mcap_str = _fmt(data.market_cap)
    verdict_word = "compliant" if passed else "non-compliant"

    return CriterionResult(
        name=name, passed=passed, value=ratio,
        threshold=cfg.DEBT_RATIO_THRESHOLD,
        detail=(
            f"Total Liabilities = {liab_str}, Market Cap = {mcap_str}. "
            f"Ratio = {pct:.1f}% ({'below' if passed else 'exceeds'} "
            f"{threshold_pct:.0f}% limit) - {verdict_word}."
        ),
        severity="pass" if passed else "fail",
    )


def _check_liquid_assets_ratio(data: StockData) -> CriterionResult:
    """Criterion 3: (Cash + Short-term Investments) / Market Cap < 30%."""
    name = "Liquid Assets Ratio"
    threshold_pct = cfg.LIQUID_ASSETS_THRESHOLD * 100

    if data.market_cap is None or data.market_cap <= 0:
        return CriterionResult(
            name=name, passed=None, value=None,
            threshold=cfg.LIQUID_ASSETS_THRESHOLD,
            detail="Cannot calculate - missing market cap.",
            severity="warn",
        )

    if data.cash_and_equivalents is None:
        return CriterionResult(
            name=name, passed=None, value=None,
            threshold=cfg.LIQUID_ASSETS_THRESHOLD,
            detail="Cannot calculate - missing cash and equivalents data.",
            severity="warn",
        )

    cash = data.cash_and_equivalents
    sti = data.short_term_investments or 0
    liquid = cash + sti

    ratio = liquid / data.market_cap
    passed = ratio < cfg.LIQUID_ASSETS_THRESHOLD
    pct = ratio * 100

    cash_str = _fmt(cash)
    sti_str = _fmt(sti)
    liquid_str = _fmt(liquid)
    mcap_str = _fmt(data.market_cap)
    verdict_word = "compliant" if passed else "non-compliant"

    # Build breakdown showing cash + STI
    if sti > 0:
        breakdown = f"Cash = {cash_str} + Short-term Investments = {sti_str} = {liquid_str}"
    else:
        breakdown = f"Cash & Equivalents = {cash_str}"

    return CriterionResult(
        name=name, passed=passed, value=ratio,
        threshold=cfg.LIQUID_ASSETS_THRESHOLD,
        detail=(
            f"{breakdown}, Market Cap = {mcap_str}. "
            f"Ratio = {pct:.1f}% ({'below' if passed else 'exceeds'} "
            f"{threshold_pct:.0f}% limit) - {verdict_word}."
        ),
        severity="pass" if passed else "fail",
    )


def _check_haram_income_ratio(data: StockData) -> CriterionResult:
    """Criterion 4: Interest Income / Total Revenue < 5%."""
    name = "Haram Income Ratio"
    threshold_pct = cfg.HARAM_INCOME_THRESHOLD * 100

    if data.total_revenue is None or data.total_revenue <= 0:
        return CriterionResult(
            name=name, passed=None, value=None,
            threshold=cfg.HARAM_INCOME_THRESHOLD,
            detail="Cannot calculate - missing or zero total revenue.",
            severity="warn",
        )

    interest = abs(data.interest_income) if data.interest_income else 0
    ratio = interest / data.total_revenue
    passed = ratio < cfg.HARAM_INCOME_THRESHOLD
    pct = ratio * 100

    interest_str = _fmt(interest)
    revenue_str = _fmt(data.total_revenue)
    verdict_word = "compliant" if passed else "non-compliant"

    if interest == 0:
        return CriterionResult(
            name=name, passed=True, value=0.0,
            threshold=cfg.HARAM_INCOME_THRESHOLD,
            detail=(
                f"No interest income reported. Total Revenue = {revenue_str}. "
                f"Ratio = 0.0% (below {threshold_pct:.0f}% limit) - compliant."
            ),
            severity="pass",
        )

    return CriterionResult(
        name=name, passed=passed, value=ratio,
        threshold=cfg.HARAM_INCOME_THRESHOLD,
        detail=(
            f"Interest Income = {interest_str}, Total Revenue = {revenue_str}. "
            f"Ratio = {pct:.1f}% ({'below' if passed else 'exceeds'} "
            f"{threshold_pct:.0f}% limit) - {verdict_word}."
        ),
        severity="pass" if passed else "fail",
    )


# ---------------------------------------------------------------------------
# Main screening functions
# ---------------------------------------------------------------------------

def screen_stock(data: StockData) -> ScreeningResult:
    """Run all 4 AAOIFI criteria and determine verdict."""
    result = ScreeningResult(
        ticker=data.ticker,
        name=data.name,
        verdict="",
        sector=data.sector,
        industry=data.industry,
        market_cap=data.market_cap,
    )

    # Check for REIT
    if data.industry and "REIT" in data.industry:
        result.notes.append("REIT: high leverage is structural, not necessarily haram")

    # Run all 4 criteria
    criteria = [
        _check_business_activity(data),
        _check_debt_ratio(data),
        _check_liquid_assets_ratio(data),
        _check_haram_income_ratio(data),
    ]
    result.criteria = criteria

    # Determine verdict
    any_fail = any(c.passed is False for c in criteria)
    any_unknown = any(c.passed is None for c in criteria)
    all_pass = all(c.passed is True for c in criteria)

    if any_fail:
        result.verdict = cfg.VERDICT_NOT_HALAL
    elif all_pass:
        result.verdict = cfg.VERDICT_HALAL
    elif any_unknown:
        result.verdict = cfg.VERDICT_DOUBTFUL
    else:
        result.verdict = cfg.VERDICT_DOUBTFUL

    # Purification ratio (interest income / revenue)
    if result.verdict == cfg.VERDICT_HALAL and data.total_revenue and data.total_revenue > 0:
        interest = abs(data.interest_income) if data.interest_income else 0
        result.purification_ratio = interest / data.total_revenue

    # REIT override: even if all financial ratios pass, flag doubtful
    if data.industry and "REIT" in data.industry and result.verdict == cfg.VERDICT_HALAL:
        result.verdict = cfg.VERDICT_DOUBTFUL
        result.notes.append("REITs require specialized Shariah review")

    return result


def _print_progress(current: int, total: int, ticker: str, verdict: str):
    """Print a progress line for ETF holdings screening."""
    bar_width = 30
    filled = int(bar_width * current / total) if total > 0 else 0
    bar = "#" * filled + "-" * (bar_width - filled)
    pct = (current / total * 100) if total > 0 else 0
    # Use \r to overwrite the line; flush to show immediately
    sys.stderr.write(
        f"\r  [{bar}] {current}/{total} ({pct:.0f}%)  {ticker:<8s} {verdict}"
        f"          "
    )
    sys.stderr.flush()


def screen_etf_holdings(ticker: str, etf_data: Optional[StockData] = None,
                        holdings_override: list | None = None) -> ScreeningResult:
    """Fetch ETF holdings, screen each one, and aggregate results."""
    # Use pre-fetched ETF info if available, otherwise fetch
    data = etf_data if etf_data is not None else fetch_stock_data(ticker)
    result = ScreeningResult(
        ticker=data.ticker,
        name=data.name,
        verdict="",
        is_etf=True,
        sector=data.sector,
        industry=data.industry,
        market_cap=data.market_cap,
    )

    holdings = holdings_override if holdings_override is not None else fetch_etf_holdings(ticker)
    if not holdings:
        result.verdict = cfg.VERDICT_INSUFFICIENT
        result.notes.append("Could not fetch ETF holdings data.")
        return result

    # Coverage = sum of all holding weights
    total_weight = sum(h.weight for h in holdings)
    result.coverage_pct = total_weight * 100

    halal_weight = 0.0
    screened_weight = 0.0
    purification_weighted_sum = 0.0
    purification_weight_total = 0.0
    haram_count = 0
    doubtful_count = 0
    halal_count = 0
    max_haram_weight = 0.0

    total = len(holdings)
    show_progress = total > 15
    if show_progress:
        sys.stderr.write(f"\n  Screening {total} holdings (this may take a few minutes)...\n")
        sys.stderr.flush()

    try:
        for i, holding in enumerate(holdings, 1):
            # Rate-limit API calls to avoid throttling
            if i > 1:
                time.sleep(cfg.ETF_SCREENING_DELAY)

            # Screen the individual holding as a stock
            try:
                holding_data = fetch_stock_data(holding.symbol)
            except Exception:
                holding_data = StockData(ticker=holding.symbol)

            if holding_data.is_etf:
                # Nested ETF - mark doubtful
                hr = EtfHoldingResult(
                    symbol=holding.symbol,
                    name=holding.name,
                    weight=holding.weight,
                    verdict=cfg.VERDICT_DOUBTFUL,
                )
                doubtful_count += 1
            elif not holding_data.name and not holding_data.sector:
                # Could not fetch data
                hr = EtfHoldingResult(
                    symbol=holding.symbol,
                    name=holding.name,
                    weight=holding.weight,
                    verdict=cfg.VERDICT_INSUFFICIENT,
                )
                doubtful_count += 1
            else:
                stock_result = screen_stock(holding_data)
                hr = EtfHoldingResult(
                    symbol=holding.symbol,
                    name=holding_data.name or holding.name,
                    weight=holding.weight,
                    verdict=stock_result.verdict,
                    purification_ratio=stock_result.purification_ratio,
                )
                if stock_result.verdict == cfg.VERDICT_HALAL:
                    halal_count += 1
                    halal_weight += holding.weight
                    if stock_result.purification_ratio is not None:
                        purification_weighted_sum += stock_result.purification_ratio * holding.weight
                        purification_weight_total += holding.weight
                elif stock_result.verdict == cfg.VERDICT_NOT_HALAL:
                    haram_count += 1
                    max_haram_weight = max(max_haram_weight, holding.weight)
                else:
                    doubtful_count += 1

            screened_weight += holding.weight
            result.etf_holdings_results.append(hr)

            # Progress output
            if show_progress:
                _print_progress(i, total, holding.symbol, hr.verdict)

    except KeyboardInterrupt:
        if show_progress:
            sys.stderr.write("\n")
        sys.stderr.write(f"\n  Interrupted after screening {len(result.etf_holdings_results)}/{total} holdings.\n")
        sys.stderr.flush()

    if show_progress:
        sys.stderr.write("\n")
        sys.stderr.flush()

    # Compliance score
    if screened_weight > 0:
        compliance_score = halal_weight / screened_weight
        result.compliance_score = compliance_score
    else:
        compliance_score = 0.0
        result.compliance_score = 0.0

    # Determine verdict
    # NOT HALAL if: any single haram holding exceeds 5% weight,
    #   OR overall compliance falls below 95% (i.e. >5% total haram weight)
    if compliance_score < cfg.ETF_COMPLIANCE_THRESHOLD and haram_count > 0:
        result.verdict = cfg.VERDICT_NOT_HALAL
        haram_pct = (1 - compliance_score) * 100
        result.notes.append(
            f"{haram_count} non-compliant holding(s) ({haram_pct:.1f}% of "
            f"screened weight) among {len(holdings)} screened."
        )
    elif compliance_score >= cfg.ETF_COMPLIANCE_THRESHOLD:
        result.verdict = cfg.VERDICT_HALAL
    elif haram_count > 0:
        result.verdict = cfg.VERDICT_DOUBTFUL
        result.notes.append(
            f"{haram_count} non-compliant holding(s) with small weight."
        )
    else:
        result.verdict = cfg.VERDICT_DOUBTFUL

    # Weighted purification ratio
    if result.verdict == cfg.VERDICT_HALAL and purification_weight_total > 0:
        result.purification_ratio = purification_weighted_sum / purification_weight_total

    # Coverage note
    if result.coverage_pct is not None and result.coverage_pct < 95:
        result.notes.append(
            f"Coverage: {result.coverage_pct:.1f}% of fund weight screened "
            f"({len(holdings)} holdings)."
        )

    return result


def screen_etf(data: StockData, deep_scan: bool = False) -> ScreeningResult:
    """Screen an ETF - check against known list, optionally deep-scan holdings."""
    is_known = data.ticker.upper() in cfg.KNOWN_SHARIAH_ETFS

    if is_known and not deep_scan:
        result = ScreeningResult(
            ticker=data.ticker,
            name=data.name,
            verdict=cfg.VERDICT_HALAL,
            is_etf=True,
            sector=data.sector,
            industry=data.industry,
            market_cap=data.market_cap,
        )
        result.notes.append("Listed as a known Shariah-compliant ETF")
        return result

    # Deep scan: screen individual holdings (pass data to avoid re-fetch)
    return screen_etf_holdings(data.ticker, etf_data=data)


def screen(data: StockData, deep_scan: bool = False) -> ScreeningResult:
    """Screen a stock or ETF and return the result."""
    if data.is_etf:
        return screen_etf(data, deep_scan=deep_scan)
    return screen_stock(data)
