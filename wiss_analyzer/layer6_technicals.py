"""
WISS - Layer 6: Technical Analysis & Entry/Exit

Calculates RSI(14), SMA(20/50/200), ATR(14), weekly price action,
and determines entry signals with stop loss and target levels.
"""

import logging
import time

import numpy as np
import pandas as pd
import yfinance as yf

from . import config
from .models import FundamentalScore, HalalResult, SentimentResult, TechnicalResult

logger = logging.getLogger(__name__)


def _compute_rsi(prices: pd.Series, period: int = 14) -> float:
    """Compute RSI for the most recent data point using Wilder method."""
    if len(prices) < period + 1:
        return float("nan")  # insufficient data — caller should check

    delta = prices.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta.where(delta < 0, 0.0))

    # Use numpy arrays for Wilder smoothing to avoid pandas CoW issues
    avg_gain = gain.rolling(window=period, min_periods=period).mean().to_numpy(dtype=float, copy=True)
    avg_loss = loss.rolling(window=period, min_periods=period).mean().to_numpy(dtype=float, copy=True)
    gain_vals = gain.to_numpy(dtype=float)
    loss_vals = loss.to_numpy(dtype=float)

    # Wilder smoothing after initial SMA
    for i in range(period, len(avg_gain)):
        avg_gain[i] = (avg_gain[i - 1] * (period - 1) + gain_vals[i]) / period
        avg_loss[i] = (avg_loss[i - 1] * (period - 1) + loss_vals[i]) / period

    last_gain = avg_gain[-1]
    last_loss = avg_loss[-1]

    if last_loss == 0:
        return 100.0
    rs = last_gain / last_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _compute_sma(prices: pd.Series, period: int) -> float:
    """Compute Simple Moving Average for the most recent data point."""
    if len(prices) < period:
        return float(prices.mean()) if len(prices) > 0 else 0.0
    return float(prices.iloc[-period:].mean())


def _compute_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> float:
    """Compute Average True Range."""
    if len(close) < 2:
        return 0.0

    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()

    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period, min_periods=period).mean()

    if atr.dropna().empty:
        return float(tr.mean())
    return float(atr.iloc[-1])


def _weekly_positive_streak(prices: pd.Series) -> int:
    """Count consecutive positive weekly returns at end of series."""
    if len(prices) < 10:
        return 0

    # Resample to weekly (Friday close)
    weekly = prices.resample("W-FRI").last().dropna()
    if len(weekly) < 2:
        return 0

    weekly_returns = weekly.pct_change().dropna()
    if weekly_returns.empty:
        return 0

    # Count from the end
    streak = 0
    for ret in reversed(weekly_returns.values):
        if ret > 0:
            streak += 1
        else:
            break

    return streak


def _analyze_single(ticker: str) -> TechnicalResult:
    """Run technical analysis for a single stock."""
    try:
        t = yf.Ticker(ticker)
        hist = t.history(period=f"{config.TECH_HISTORY_DAYS}d")
    except Exception as e:
        logger.debug("  yfinance error for %s: %s", ticker, e)
        return _default_result(ticker)

    if hist.empty or len(hist) < 20:
        return _default_result(ticker)

    close = hist["Close"]
    high = hist["High"]
    low = hist["Low"]

    current_price = float(close.iloc[-1])

    # Calculate indicators
    rsi_raw = _compute_rsi(close)
    rsi = 50.0 if np.isnan(rsi_raw) else rsi_raw
    sma_20 = _compute_sma(close, 20)
    sma_50 = _compute_sma(close, 50)
    sma_200 = _compute_sma(close, 200)
    atr = _compute_atr(high, low, close)
    streak = _weekly_positive_streak(close)

    # Entry signal checks
    trend_aligned = current_price > sma_50 and current_price > sma_200
    rsi_ok = not np.isnan(rsi_raw) and config.RSI_OVERSOLD < rsi < config.RSI_OVERBOUGHT
    streak_ok = streak >= config.MIN_WEEKLY_STREAK

    entry_signal = trend_aligned and rsi_ok and streak_ok

    # Entry/exit levels
    entry = current_price
    stop_loss = entry * (1 - config.STOP_LOSS_PCT)
    target = entry * (1 + config.TARGET_PCT)

    # Warnings
    warnings = []
    if np.isnan(rsi_raw):
        warnings.append("RSI unavailable — insufficient price history")
    elif rsi > config.RSI_TAKE_PROFITS:
        warnings.append(f"RSI={rsi:.0f} — strongly overbought, consider taking profits")
    elif rsi > config.RSI_OVERBOUGHT:
        warnings.append(f"RSI={rsi:.0f} — overbought, consider waiting")
    elif rsi < config.RSI_OVERSOLD:
        warnings.append(f"RSI={rsi:.0f} — oversold, potential bounce")
    if current_price < sma_50:
        warnings.append("Price below SMA(50)")
    if current_price < sma_200:
        warnings.append("Price below SMA(200) — downtrend")

    return TechnicalResult(
        ticker=ticker,
        current_price=current_price,
        rsi_14=rsi,
        sma_20=sma_20,
        sma_50=sma_50,
        sma_200=sma_200,
        atr_14=atr,
        weekly_positive_streak=streak,
        trend_aligned=trend_aligned,
        entry_signal=entry_signal,
        suggested_entry=entry,
        stop_loss=stop_loss,
        soft_target=target,
        warnings=warnings,
    )


def _default_result(ticker: str) -> TechnicalResult:
    """Return a neutral default result when data is unavailable."""
    return TechnicalResult(
        ticker=ticker, current_price=0.0, rsi_14=float("nan"),
        sma_20=0.0, sma_50=0.0, sma_200=0.0, atr_14=0.0,
        weekly_positive_streak=0, trend_aligned=False,
        entry_signal=False, suggested_entry=0.0,
        stop_loss=0.0, soft_target=0.0,
        warnings=["Insufficient price data"],
    )


def run_layer6(
    stocks: list[tuple[FundamentalScore, HalalResult, SentimentResult]],
) -> list[tuple[FundamentalScore, HalalResult, SentimentResult, TechnicalResult]]:
    """
    Execute Layer 6: Technical Analysis.

    For each passing stock, calculate RSI, SMAs, ATR, weekly streaks,
    and determine entry/exit levels.
    """
    logger.info("=" * 60)
    logger.info("LAYER 6: Technical Analysis & Entry/Exit")
    logger.info("=" * 60)

    logger.info("  Analyzing %d stocks...", len(stocks))

    results: list[tuple[FundamentalScore, HalalResult, SentimentResult, TechnicalResult]] = []

    for i, (fund, halal, sentiment) in enumerate(stocks, 1):
        if i % 20 == 0:
            logger.info("  Analyzing %d/%d...", i, len(stocks))

        tech = _analyze_single(fund.ticker)
        results.append((fund, halal, sentiment, tech))

        time.sleep(config.YFINANCE_DELAY)

    # Summary
    entry_count = sum(1 for _, _, _, t in results if t.entry_signal)
    trend_count = sum(1 for _, _, _, t in results if t.trend_aligned)
    warn_count = sum(1 for _, _, _, t in results if t.warnings)

    logger.info("-" * 40)
    logger.info("  Entry signals: %d / %d", entry_count, len(results))
    logger.info("  In uptrend: %d / %d", trend_count, len(results))
    logger.info("  With warnings: %d / %d", warn_count, len(results))

    return results
