"""
SABR Halal Stock Screener - Analyzer

AAOIFI-standard 4-criterion screening logic with verdict and purification ratio.
"""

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
# Individual criterion functions
# ---------------------------------------------------------------------------

def _check_business_activity(data: StockData) -> CriterionResult:
    """Criterion 1: Business must not be in a prohibited industry."""
    name = "Business Activity"

    # Check prohibited industry
    if data.industry in cfg.PROHIBITED_INDUSTRIES:
        return CriterionResult(
            name=name, passed=False, value=None, threshold=None,
            detail=f"Prohibited industry: {data.industry}",
            severity="fail",
        )

    # Check prohibited sector
    if data.sector in cfg.PROHIBITED_SECTORS:
        return CriterionResult(
            name=name, passed=False, value=None, threshold=None,
            detail=f"Prohibited sector: {data.sector}",
            severity="fail",
        )

    # Check prohibited keywords in company name
    name_lower = data.name.lower()
    for keyword in cfg.PROHIBITED_KEYWORDS:
        if keyword in name_lower:
            return CriterionResult(
                name=name, passed=False, value=None, threshold=None,
                detail=f"Prohibited keyword in name: '{keyword}'",
                severity="fail",
            )

    # Check doubtful industries
    if data.industry in cfg.DOUBTFUL_INDUSTRIES:
        return CriterionResult(
            name=name, passed=None, value=None, threshold=None,
            detail=f"Doubtful industry: {data.industry} (manual review needed)",
            severity="warn",
        )

    # Missing sector/industry data
    if not data.sector and not data.industry:
        return CriterionResult(
            name=name, passed=None, value=None, threshold=None,
            detail="No sector/industry data available",
            severity="warn",
        )

    # Passed
    detail = f"Sector: {data.sector}, Industry: {data.industry}"
    return CriterionResult(
        name=name, passed=True, value=None, threshold=None,
        detail=detail, severity="pass",
    )


def _check_debt_ratio(data: StockData) -> CriterionResult:
    """Criterion 2: Total Liabilities / Market Cap < 30%."""
    name = "Debt Ratio (Liabilities/MCap)"

    if data.total_liabilities is None or data.market_cap is None or data.market_cap <= 0:
        return CriterionResult(
            name=name, passed=None, value=None,
            threshold=cfg.DEBT_RATIO_THRESHOLD,
            detail="Missing data: total liabilities or market cap",
            severity="warn",
        )

    ratio = data.total_liabilities / data.market_cap
    passed = ratio < cfg.DEBT_RATIO_THRESHOLD
    pct = ratio * 100
    threshold_pct = cfg.DEBT_RATIO_THRESHOLD * 100

    return CriterionResult(
        name=name, passed=passed, value=ratio,
        threshold=cfg.DEBT_RATIO_THRESHOLD,
        detail=f"{pct:.1f}% {'<' if passed else '>='} {threshold_pct:.0f}% threshold",
        severity="pass" if passed else "fail",
    )


def _check_liquid_assets_ratio(data: StockData) -> CriterionResult:
    """Criterion 3: (Cash + Short-term Investments) / Market Cap < 30%."""
    name = "Liquid Assets Ratio"

    cash = data.cash_and_equivalents or 0
    sti = data.short_term_investments or 0
    liquid = cash + sti

    if data.market_cap is None or data.market_cap <= 0:
        return CriterionResult(
            name=name, passed=None, value=None,
            threshold=cfg.LIQUID_ASSETS_THRESHOLD,
            detail="Missing data: market cap",
            severity="warn",
        )

    if data.cash_and_equivalents is None:
        return CriterionResult(
            name=name, passed=None, value=None,
            threshold=cfg.LIQUID_ASSETS_THRESHOLD,
            detail="Missing data: cash and equivalents",
            severity="warn",
        )

    ratio = liquid / data.market_cap
    passed = ratio < cfg.LIQUID_ASSETS_THRESHOLD
    pct = ratio * 100
    threshold_pct = cfg.LIQUID_ASSETS_THRESHOLD * 100

    return CriterionResult(
        name=name, passed=passed, value=ratio,
        threshold=cfg.LIQUID_ASSETS_THRESHOLD,
        detail=f"{pct:.1f}% {'<' if passed else '>='} {threshold_pct:.0f}% threshold",
        severity="pass" if passed else "fail",
    )


def _check_haram_income_ratio(data: StockData) -> CriterionResult:
    """Criterion 4: Interest Income / Total Revenue < 5%."""
    name = "Haram Income Ratio"

    if data.total_revenue is None or data.total_revenue <= 0:
        return CriterionResult(
            name=name, passed=None, value=None,
            threshold=cfg.HARAM_INCOME_THRESHOLD,
            detail="Missing data: total revenue",
            severity="warn",
        )

    interest = abs(data.interest_income) if data.interest_income else 0
    ratio = interest / data.total_revenue
    passed = ratio < cfg.HARAM_INCOME_THRESHOLD
    pct = ratio * 100
    threshold_pct = cfg.HARAM_INCOME_THRESHOLD * 100

    return CriterionResult(
        name=name, passed=passed, value=ratio,
        threshold=cfg.HARAM_INCOME_THRESHOLD,
        detail=f"{pct:.1f}% {'<' if passed else '>='} {threshold_pct:.0f}% threshold",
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


def screen_etf_holdings(ticker: str) -> ScreeningResult:
    """Fetch ETF holdings, screen each one, and aggregate results."""
    # Fetch basic ETF info
    data = fetch_stock_data(ticker)
    result = ScreeningResult(
        ticker=data.ticker,
        name=data.name,
        verdict="",
        is_etf=True,
        sector=data.sector,
        industry=data.industry,
        market_cap=data.market_cap,
    )

    holdings = fetch_etf_holdings(ticker)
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

    for holding in holdings:
        # Screen the individual holding as a stock
        holding_data = fetch_stock_data(holding.symbol)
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

    # Compliance score
    if screened_weight > 0:
        compliance_score = halal_weight / screened_weight
        result.compliance_score = compliance_score
    else:
        compliance_score = 0.0
        result.compliance_score = 0.0

    # Determine verdict
    if haram_count > 0 and max_haram_weight > cfg.ETF_MAX_HARAM_WEIGHT:
        result.verdict = cfg.VERDICT_NOT_HALAL
        result.notes.append(
            f"{haram_count} non-compliant holding(s) detected in top {len(holdings)}."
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
    result.notes.append(
        f"Full ETF may have many more holdings; only top {len(holdings)} screened."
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

    # Deep scan: screen individual holdings
    return screen_etf_holdings(data.ticker)


def screen(data: StockData, deep_scan: bool = False) -> ScreeningResult:
    """Screen a stock or ETF and return the result."""
    if data.is_etf:
        return screen_etf(data, deep_scan=deep_scan)
    return screen_stock(data)
