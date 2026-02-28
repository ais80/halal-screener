"""
SABR Halal Stock Screener - Configuration

AAOIFI-standard thresholds, prohibited industry lists, and display settings.
"""

# ---------------------------------------------------------------------------
# AAOIFI Financial Screening Thresholds
# ---------------------------------------------------------------------------
DEBT_RATIO_THRESHOLD = 0.30          # Total Liabilities / Market Cap < 30%
LIQUID_ASSETS_THRESHOLD = 0.30       # (Cash + Short-term Investments) / Market Cap < 30%
HARAM_INCOME_THRESHOLD = 0.05        # Interest Income / Total Revenue < 5%

# ---------------------------------------------------------------------------
# AAOIFI ETF Holdings Screening Thresholds
# ---------------------------------------------------------------------------
ETF_COMPLIANCE_THRESHOLD = 0.95      # 95% of screened weight must be halal
ETF_MAX_HARAM_WEIGHT = 0.05          # No single haram holding > 5%

# ---------------------------------------------------------------------------
# Prohibited Industries (exact yfinance industry strings)
# ---------------------------------------------------------------------------
PROHIBITED_INDUSTRIES = {
    # Alcohol
    "Beverages - Brewers",
    "Beverages - Wineries & Distilleries",
    # Gambling
    "Gambling",
    "Resorts & Casinos",
    # Conventional banking & finance
    "Banks - Regional",
    "Banks - Diversified",
    "Credit Services",
    "Mortgage Finance",
    "Capital Markets",
    # Insurance
    "Insurance - Life",
    "Insurance - Property & Casualty",
    "Insurance - Diversified",
    "Insurance - Specialty",
    "Insurance - Reinsurance",
    "Insurance Brokers",
    # Tobacco
    "Tobacco",
    # Defense / Weapons
    "Aerospace & Defense",
}

# Prohibited sectors (entire sector is haram)
PROHIBITED_SECTORS = set()  # None currently - screening is at industry level

# ---------------------------------------------------------------------------
# Prohibited Keywords (matched against company name, case-insensitive)
# ---------------------------------------------------------------------------
PROHIBITED_KEYWORDS = [
    "cannabis", "marijuana", "weed",
    "alcohol", "brewery", "brewing", "distiller", "wine", "spirits", "liquor",
    "casino", "gambling", "betting", "wagering",
    "pork", "swine",
    "tobacco", "cigarette", "cigar",
    "adult entertainment", "pornograph",
]

# ---------------------------------------------------------------------------
# Doubtful Industries (require manual review / closer inspection)
# ---------------------------------------------------------------------------
DOUBTFUL_INDUSTRIES = {
    "Entertainment",
    "Restaurants",
    "Packaged Foods",
    "Leisure",
    "Hotels & Resorts",   # may have alcohol revenue
}

# ---------------------------------------------------------------------------
# Known Shariah-Compliant ETFs
# ---------------------------------------------------------------------------
KNOWN_SHARIAH_ETFS = {
    "SPUS",   # SP Funds S&P 500 Sharia Industry Exclusions ETF
    "HLAL",   # Wahed FTSE USA Shariah ETF
    "UMMA",   # Wahed Dow Jones Islamic World ETF
    "SPRE",   # SP Funds S&P Global REIT Sharia ETF
    "SPSK",   # SP Funds Dow Jones Sukuk ETF
    "ISDU",   # iShares MSCI USA Islamic UCITS ETF
    "ISDE",   # iShares MSCI EM Islamic UCITS ETF
    "APTS",   # Wahed Apartment REIT ETF
}

# ---------------------------------------------------------------------------
# Verdict Strings
# ---------------------------------------------------------------------------
VERDICT_HALAL = "HALAL"
VERDICT_NOT_HALAL = "NOT HALAL"
VERDICT_DOUBTFUL = "DOUBTFUL"
VERDICT_INSUFFICIENT = "INSUFFICIENT DATA"

# ---------------------------------------------------------------------------
# ANSI Color Codes
# ---------------------------------------------------------------------------
class Colors:
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RESET = "\033[0m"
    WHITE = "\033[97m"

class NoColors:
    GREEN = ""
    RED = ""
    YELLOW = ""
    CYAN = ""
    BOLD = ""
    DIM = ""
    RESET = ""
    WHITE = ""
