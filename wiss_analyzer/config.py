"""
WISS - Configuration

WISS-specific settings: ISM-to-GICS sector mapping, screening thresholds,
sentiment keywords, composite scoring weights, and output paths.
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "cache"
OUTPUT_DIR = BASE_DIR / "output"

# ---------------------------------------------------------------------------
# ISM Industry → GICS Sector mapping
# Maps each of the 36 ISM industries to investable GICS sectors.
# When multiple ISM industries map to the same sector, the best rank wins.
# ---------------------------------------------------------------------------
ISM_TO_GICS: dict[str, list[str]] = {
    # Manufacturing (18)
    "Apparel, Leather & Allied Products":            ["Consumer Discretionary"],
    "Chemical Products":                             ["Materials"],
    "Computer & Electronic Products":                ["Information Technology"],
    "Electrical Equipment, Appliances & Components": ["Industrials"],
    "Fabricated Metal Products":                      ["Industrials", "Materials"],
    "Food, Beverage & Tobacco Products":              ["Consumer Staples"],
    "Furniture & Related Products":                   ["Consumer Discretionary"],
    "Machinery":                                      ["Industrials"],
    "Miscellaneous Manufacturing":                    ["Industrials"],
    "Nonmetallic Mineral Products":                   ["Materials"],
    "Paper Products":                                 ["Materials"],
    "Petroleum & Coal Products":                      ["Energy"],
    "Plastics & Rubber Products":                     ["Materials"],
    "Primary Metals":                                 ["Materials"],
    "Printing & Related Support Activities":          ["Industrials"],
    "Textile Mills":                                  ["Consumer Discretionary"],
    "Transportation Equipment":                       ["Industrials", "Consumer Discretionary"],
    "Wood Products":                                  ["Materials"],
    # Services (18)
    "Accommodation & Food Services":                  ["Consumer Discretionary"],
    "Agriculture, Forestry, Fishing & Hunting":       ["Consumer Staples", "Materials"],
    "Arts, Entertainment & Recreation":               ["Communication Services"],
    "Construction":                                   ["Industrials"],
    "Educational Services":                           ["Consumer Discretionary"],
    "Finance & Insurance":                            ["Financials"],
    "Health Care & Social Assistance":                ["Health Care"],
    "Information":                                    ["Information Technology", "Communication Services"],
    "Management of Companies & Support Services":     ["Industrials"],
    "Mining":                                         ["Energy", "Materials"],
    "Other Services":                                 ["Industrials"],
    "Professional, Scientific & Technical Services":  ["Information Technology", "Industrials"],
    "Public Administration":                          [],  # Not investable
    "Real Estate, Rental & Leasing":                  ["Real Estate"],
    "Retail Trade":                                   ["Consumer Discretionary", "Consumer Staples"],
    "Transportation & Warehousing":                   ["Industrials"],
    "Utilities":                                      ["Utilities"],
    "Wholesale Trade":                                ["Industrials", "Consumer Discretionary"],
}

# All 11 GICS sectors
GICS_SECTORS = [
    "Communication Services",
    "Consumer Discretionary",
    "Consumer Staples",
    "Energy",
    "Financials",
    "Health Care",
    "Industrials",
    "Information Technology",
    "Materials",
    "Real Estate",
    "Utilities",
]

# ---------------------------------------------------------------------------
# Fundamental screening thresholds
# ---------------------------------------------------------------------------
BETA_MAX = 2.0
MIN_MARKET_CAP = 2_000_000_000  # $2B
YFINANCE_DELAY = 0.3            # seconds between API calls

# ---------------------------------------------------------------------------
# Sector rotation rules (macro overlay)
# ---------------------------------------------------------------------------
CSI_BULLISH_THRESHOLD = 80      # favor Consumer Discretionary
CSI_BEARISH_THRESHOLD = 70      # favor Consumer Staples
ROTATION_BOOST = 2.0            # points added/subtracted for rotation signals

# ---------------------------------------------------------------------------
# Sentiment analysis keywords
# ---------------------------------------------------------------------------
POSITIVE_KEYWORDS = [
    "upgrade", "beat", "surge", "record", "strong", "growth", "outperform",
    "raises", "bullish", "profit", "gain", "positive", "exceeded", "innovation",
    "partnership", "expansion", "contract win", "approval", "buy", "revenue growth",
    "breakout", "momentum", "dividend", "share buyback", "acquisition",
]

NEGATIVE_KEYWORDS = [
    "downgrade", "miss", "decline", "weak", "loss", "cut", "recall",
    "lawsuit", "investigation", "layoff", "debt", "warning", "bearish",
    "risk", "fine", "penalty", "default", "bankruptcy", "sell", "fraud",
    "overvalued", "downside", "slowdown", "recession", "crash",
]

EARNINGS_CATALYST_DAYS = 14     # flag earnings within N days

# ---------------------------------------------------------------------------
# Technical analysis thresholds
# ---------------------------------------------------------------------------
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
RSI_TAKE_PROFITS = 80
STOP_LOSS_PCT = 0.10            # 10% below entry
TARGET_PCT = 0.30               # 30% above entry
MIN_WEEKLY_STREAK = 3           # consecutive positive weeks for entry signal
TECH_HISTORY_DAYS = 365         # 1 year of daily data for SMA(200)

# ---------------------------------------------------------------------------
# Composite scoring weights (total = 100)
# ---------------------------------------------------------------------------
SCORE_WEIGHTS = {
    "world":        20,
    "industry":     20,
    "fundamentals": 20,
    "halal":        15,
    "sentiment":    10,
    "technicals":   15,
}

# Action thresholds
SCORE_BUY_THRESHOLD = 70
SCORE_WATCH_THRESHOLD = 50

# ---------------------------------------------------------------------------
# Stock universe
# ---------------------------------------------------------------------------
SP500_WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
UNIVERSE_CACHE_TTL_DAYS = 7     # refresh S&P 500 list weekly

# ---------------------------------------------------------------------------
# Correlation validation
# ---------------------------------------------------------------------------
CORRELATION_HEALTHY_THRESHOLD = 0.5
CORRELATION_WINDOW_MONTHS = 12
CORRELATION_MAX_LAG = 12

CORRELATION_PAIRS = [
    {
        "name": "Mfg Confidence vs S&P 500",
        "series_a": "Mfg Confidence (OECD proxy)",
        "series_b": "S&P 500 QoQ %",
        "dataset_a": "us",
        "dataset_b": "sp500",
    },
    {
        "name": "Consumer Sentiment vs GDP",
        "series_a": "UoM Consumer Sentiment",
        "series_b": "GDP Growth (QoQ Ann.)",
        "dataset_a": "us",
        "dataset_b": "us",
    },
    {
        "name": "Building Permits vs Housing Starts",
        "series_a": "Building Permits",
        "series_b": "Housing Starts",
        "dataset_a": "us",
        "dataset_b": "us",
    },
    {
        "name": "EU Consumer Conf vs S&P 500",
        "series_a": "EU Consumer Conf (Euro Area)",
        "series_b": "S&P 500 QoQ %",
        "dataset_a": "eu_esi",
        "dataset_b": "sp500",
    },
]

# ---------------------------------------------------------------------------
# Output settings
# ---------------------------------------------------------------------------
DEFAULT_TOP_N = 10
EXCEL_FILENAME = "WISS_Analysis.xlsx"
