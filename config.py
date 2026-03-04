"""
SABR World Economic View - Configuration

FRED API Key Setup:
  1. Go to https://fred.stlouisfed.org/
  2. Create a free account (top right -> "My Account")
  3. Go to My Account -> API Keys -> "Request API Key"
  4. Paste the key below
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# FRED API Key  (set here or via environment variable FRED_API_KEY)
# ---------------------------------------------------------------------------
FRED_API_KEY = os.environ.get("FRED_API_KEY", "5bd794e04eeb48e9929ee194903cc48d")

# ---------------------------------------------------------------------------
# File paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "cache"
OUTPUT_DIR = BASE_DIR
EXCEL_OUTPUT = OUTPUT_DIR / "World Economic View.xlsx"
HTML_OUTPUT = OUTPUT_DIR / "dashboard.html"

# ---------------------------------------------------------------------------
# FRED Series IDs - US Indicators
# ---------------------------------------------------------------------------
US_SERIES = {
    # GDP & broad economy
    "GDP Growth (QoQ Ann.)":        "A191RL1Q225SBEA",
    "CPI (All Urban)":              "CPIAUCSL",
    "Fed Funds Rate":               "FEDFUNDS",
    "Unemployment Rate":            "UNRATE",

    # Consumer sentiment
    "UoM Consumer Sentiment":       "UMCSENT",

    # ISM Manufacturing (OECD proxy - ISM removed from FRED in 2016)
    "Mfg Confidence (OECD proxy)":  "BSCICP02USM460S",
    # ISM New Orders & Services PMI: not on FRED - enter manually or use ISM Instructions sheet
    # Alternative: Durable Goods New Orders as proxy for manufacturing orders
    "Durable Goods New Orders":     "DGORDER",

    # Housing
    "Building Permits":             "PERMIT",
    "Housing Starts":               "HOUST",
    "Housing Completions":          "COMPUTSA",

    # Conference Board LEI
    "Conference Board LEI":         "USSLIND",
}

# ---------------------------------------------------------------------------
# FRED Series IDs - UK Indicators
# ---------------------------------------------------------------------------
UK_SERIES = {
    "UK GDP Growth":                "NAEXKP01GBQ657S",
    "UK CPI YoY":                   "GBRCPIALLMINMEI",
    "UK Unemployment":              "LRHUTTTTGBM156S",
    "UK Bank Rate":                 "IUDSOIA",           # Sterling Overnight Index Average (proxy)
}

# ---------------------------------------------------------------------------
# FRED Series IDs - China Indicators
# ---------------------------------------------------------------------------
CHINA_SERIES = {
    "China GDP (current USD)":      "MKTGDPCNA646NWDB",
    "China CPI YoY":                "CHNCPIALLMINMEI",
}

# ---------------------------------------------------------------------------
# EU Economic Sentiment Indicator
# ---------------------------------------------------------------------------
EU_ESI_URL = (
    "https://economy-finance.ec.europa.eu/document/download/"
    "7dc740de-7bc8-4937-9e2e-ba22f4d8e1e3_en"
    "?filename=survey_data_bcs_nace2.zip"
)
# Fallback: individual country ESI series on FRED
EU_ESI_FRED_SERIES = {
    "EU Consumer Conf (Euro Area)": "CSCICP02EZM460S",
    "EU Consumer Conf (Germany)":   "CSCICP02DEM460S",
    "EU Consumer Conf (France)":    "CSCICP02FRM460S",
    "EU Consumer Conf (Italy)":     "CSCICP02ITM460S",
    "EU Consumer Conf (Spain)":     "CSCICP02ESM460S",
}

# ---------------------------------------------------------------------------
# S&P 500 ticker for yfinance
# ---------------------------------------------------------------------------
SP500_TICKER = "^GSPC"

# ---------------------------------------------------------------------------
# Thresholds for analysis
# ---------------------------------------------------------------------------
THRESHOLDS = {
    "PMI": {
        "expansion": 50,
    },
    "CSI": {
        "bullish": 80,
        "neutral_high": 80,
        "neutral_low": 70,
        "bearish": 60,
    },
    "EU_ESI": {
        "baseline": 100,
    },
}

# ---------------------------------------------------------------------------
# Region definitions
# ---------------------------------------------------------------------------
REGIONS = ["US", "EU", "UK", "China"]

# ---------------------------------------------------------------------------
# ISM Manufacturing Industries (18 industries)
# ---------------------------------------------------------------------------
ISM_MFG_INDUSTRIES = [
    "Apparel, Leather & Allied Products",
    "Chemical Products",
    "Computer & Electronic Products",
    "Electrical Equipment, Appliances & Components",
    "Fabricated Metal Products",
    "Food, Beverage & Tobacco Products",
    "Furniture & Related Products",
    "Machinery",
    "Miscellaneous Manufacturing",
    "Nonmetallic Mineral Products",
    "Paper Products",
    "Petroleum & Coal Products",
    "Plastics & Rubber Products",
    "Primary Metals",
    "Printing & Related Support Activities",
    "Textile Mills",
    "Transportation Equipment",
    "Wood Products",
]

# ---------------------------------------------------------------------------
# ISM Services Industries (18 industries)
# ---------------------------------------------------------------------------
ISM_SVC_INDUSTRIES = [
    "Accommodation & Food Services",
    "Agriculture, Forestry, Fishing & Hunting",
    "Arts, Entertainment & Recreation",
    "Construction",
    "Educational Services",
    "Finance & Insurance",
    "Health Care & Social Assistance",
    "Information",
    "Management of Companies & Support Services",
    "Mining",
    "Other Services",
    "Professional, Scientific & Technical Services",
    "Public Administration",
    "Real Estate, Rental & Leasing",
    "Retail Trade",
    "Transportation & Warehousing",
    "Utilities",
    "Wholesale Trade",
]

# ---------------------------------------------------------------------------
# Month name lookup (for ISM PDF parsing)
# ---------------------------------------------------------------------------
MONTH_NAMES = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}

# ---------------------------------------------------------------------------
# History depth (months to fetch for trend analysis)
# ---------------------------------------------------------------------------
HISTORY_MONTHS = 24

# ---------------------------------------------------------------------------
# Halal Screening Settings (S&P 500 universe screening)
# ---------------------------------------------------------------------------
HALAL_YFINANCE_DELAY = 0.3          # seconds between yfinance calls
HALAL_CACHE_FILE = CACHE_DIR / "halal_screening_results.json"
HALAL_CACHE_TTL_HOURS = 168         # 7 days
HALAL_PROGRESS_INTERVAL = 25        # log progress every N stocks
