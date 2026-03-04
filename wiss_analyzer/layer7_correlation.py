"""
WISS - Layer 7: Correlation Validation

Computes rolling Pearson correlation between leading indicators
and economic/market outcomes, with lag analysis.
"""

import logging

import numpy as np
import pandas as pd

from . import config
from .models import WorldView, CorrelationCheck

logger = logging.getLogger(__name__)


def _align_monthly(
    series_a: pd.Series,
    series_b: pd.Series,
) -> tuple[pd.Series, pd.Series]:
    """Align two series to monthly frequency on a common date range."""
    a = series_a.dropna().resample("MS").last().dropna()
    b = series_b.dropna().resample("MS").last().dropna()

    # Align to common dates
    common = a.index.intersection(b.index)
    if len(common) < 6:
        return pd.Series(dtype=float), pd.Series(dtype=float)

    return a.loc[common], b.loc[common]


def _rolling_correlation(
    series_a: pd.Series,
    series_b: pd.Series,
    window: int = 12,
    max_lag: int = 12,
) -> tuple[float, float, int]:
    """
    Compute rolling correlation with lag analysis.

    Tests lags from 0 to max_lag months on series_a (the leading indicator).
    Returns (current_corr_at_best_lag, avg_12mo_corr, optimal_lag).
    """
    if len(series_a) < window or len(series_b) < window:
        return 0.0, 0.0, 0

    best_lag = 0
    best_avg = -2.0

    for lag in range(0, min(max_lag + 1, len(series_a) - window)):
        # Shift series_a forward by lag periods (it leads)
        if lag > 0:
            a_shifted = series_a.iloc[:-lag]
            b_aligned = series_b.iloc[lag:]
        else:
            a_shifted = series_a
            b_aligned = series_b

        # Align lengths
        min_len = min(len(a_shifted), len(b_aligned))
        if min_len < window:
            continue

        a_vals = a_shifted.iloc[-min_len:].values
        b_vals = b_aligned.iloc[-min_len:].values

        # Rolling correlation
        corrs = []
        for i in range(window, min_len + 1):
            chunk_a = a_vals[i - window:i]
            chunk_b = b_vals[i - window:i]

            if np.std(chunk_a) == 0 or np.std(chunk_b) == 0:
                continue
            c = np.corrcoef(chunk_a, chunk_b)[0, 1]
            if not np.isnan(c):
                corrs.append(c)

        if corrs:
            avg_corr = sum(corrs) / len(corrs)
            if avg_corr > best_avg:
                best_avg = avg_corr
                best_lag = lag

    # No valid correlations found in any lag
    if best_avg < -1.0:
        return 0.0, 0.0, 0

    # Get current correlation at the best lag
    if best_lag > 0:
        a_shifted = series_a.iloc[:-best_lag]
        b_aligned = series_b.iloc[best_lag:]
    else:
        a_shifted = series_a
        b_aligned = series_b

    min_len = min(len(a_shifted), len(b_aligned))
    if min_len >= window:
        a_vals = a_shifted.iloc[-window:].values
        b_vals = b_aligned.iloc[-window:].values
        if np.std(a_vals) > 0 and np.std(b_vals) > 0:
            current = float(np.corrcoef(a_vals, b_vals)[0, 1])
        else:
            current = 0.0
    else:
        current = best_avg

    return current, best_avg, best_lag


def _generate_commentary(
    pair_name: str,
    current: float,
    avg: float,
    lag: int,
    healthy: bool,
) -> str:
    """Generate human-readable commentary for a correlation pair."""
    strength = "strong" if abs(current) > 0.7 else "moderate" if abs(current) > 0.4 else "weak"

    if not healthy:
        return (
            f"{pair_name}: Correlation has BROKEN DOWN (r={current:.2f}). "
            f"Historical avg={avg:.2f} at {lag}-month lag. "
            f"This indicator may no longer be a reliable leading signal."
        )

    if lag == 0:
        lag_note = "coincident (no lag)"
    else:
        lag_note = f"{lag}-month lead"

    return (
        f"{pair_name}: {strength} correlation (r={current:.2f}, avg={avg:.2f}). "
        f"Optimal timing: {lag_note}. Indicator relationship is healthy."
    )


def run_layer7(world: WorldView) -> list[CorrelationCheck]:
    """
    Execute Layer 7: Correlation Validation.

    Tests each configured correlation pair to verify leading
    indicators still correlate with economic/market outcomes.
    """
    logger.info("=" * 60)
    logger.info("LAYER 7: Correlation Validation")
    logger.info("=" * 60)

    results: list[CorrelationCheck] = []
    datasets = world.datasets

    for pair in config.CORRELATION_PAIRS:
        name = pair["name"]
        ds_a = pair["dataset_a"]
        ds_b = pair["dataset_b"]
        col_a = pair["series_a"]
        col_b = pair["series_b"]

        # Get series
        df_a = datasets.get(ds_a)
        df_b = datasets.get(ds_b)

        if df_a is None or col_a not in df_a.columns:
            logger.warning("  Skipping %s — %s/%s not available", name, ds_a, col_a)
            results.append(CorrelationCheck(
                pair_name=name, current_correlation=0.0,
                avg_12mo_correlation=0.0, optimal_lag_months=0,
                is_healthy=True, commentary=f"{name}: Data not available for analysis",
            ))
            continue

        if df_b is None or col_b not in df_b.columns:
            logger.warning("  Skipping %s — %s/%s not available", name, ds_b, col_b)
            results.append(CorrelationCheck(
                pair_name=name, current_correlation=0.0,
                avg_12mo_correlation=0.0, optimal_lag_months=0,
                is_healthy=True, commentary=f"{name}: Data not available for analysis",
            ))
            continue

        series_a = df_a[col_a]
        series_b = df_b[col_b]

        # Align to monthly
        a_monthly, b_monthly = _align_monthly(series_a, series_b)

        if a_monthly.empty:
            logger.warning("  Skipping %s — insufficient overlapping data", name)
            results.append(CorrelationCheck(
                pair_name=name, current_correlation=0.0,
                avg_12mo_correlation=0.0, optimal_lag_months=0,
                is_healthy=True,
                commentary=f"{name}: Insufficient overlapping data for correlation analysis",
            ))
            continue

        # Compute correlation
        current, avg, lag = _rolling_correlation(
            a_monthly, b_monthly,
            window=config.CORRELATION_WINDOW_MONTHS,
            max_lag=config.CORRELATION_MAX_LAG,
        )

        healthy = current > config.CORRELATION_HEALTHY_THRESHOLD
        commentary = _generate_commentary(name, current, avg, lag, healthy)

        results.append(CorrelationCheck(
            pair_name=name,
            current_correlation=current,
            avg_12mo_correlation=avg,
            optimal_lag_months=lag,
            is_healthy=healthy,
            commentary=commentary,
        ))

        status = "HEALTHY" if healthy else "WARNING"
        logger.info("  [%s] %s: r=%.2f, avg=%.2f, lag=%dmo", status, name, current, avg, lag)

    # Summary
    healthy_count = sum(1 for c in results if c.is_healthy)
    logger.info("-" * 40)
    logger.info("  Correlation health: %d/%d pairs healthy", healthy_count, len(results))

    return results
