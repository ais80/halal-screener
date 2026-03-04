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
ETF_SCREENING_DELAY = 1.5            # Seconds between yfinance API calls
ETF_BATCH_LOG_INTERVAL = 10          # Log progress every N holdings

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
    "Credit Services",          # Note: payment networks (V, MA) exempted below
    "Mortgage Finance",
    "Specialty Finance",        # fintech lenders (Affirm, SoFi, Upstart)
    "Capital Markets",
    # Insurance (conventional insurance involves gharar)
    "Insurance - Life",
    "Insurance - Property & Casualty",
    "Insurance - Diversified",
    "Insurance - Specialty",
    "Insurance - Reinsurance",
    "Insurance Brokers",
    # Tobacco
    "Tobacco",
}

# ---------------------------------------------------------------------------
# Industry-Specific Ticker Exemptions
# ---------------------------------------------------------------------------
# yfinance sometimes groups fundamentally different business models under one
# industry label. These exemptions let specific companies bypass the industry
# prohibition and be screened on their actual financial ratios (Criteria 2-4).
#
# Exempted companies MUST still pass all financial ratio tests to be halal.
# ---------------------------------------------------------------------------
INDUSTRY_EXEMPTIONS = {
    # Maps: industry -> { ticker: reason }
    # Visa and Mastercard are payment NETWORK operators. They earn revenue
    # from per-transaction processing fees, not from issuing credit or
    # earning interest. They do not lend money to consumers. Banks that
    # issue Visa/MC-branded cards bear the credit risk and interest income.
    # Recognized as compliant by most AAOIFI-aligned screeners (Zoya,
    # Musaffa, Islamicly). Note: American Express (AXP) is NOT exempted
    # because it is both a network AND a direct credit issuer.
    "Credit Services": {
        "V": "payment network operator (earns transaction fees, does not lend or charge interest)",
        "MA": "payment network operator (earns transaction fees, does not lend or charge interest)",
    },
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
    "Aerospace & Defense",  # mixes commercial aerospace (Boeing) with weapons mfg (Lockheed)
    "Entertainment",
    "Restaurants",          # may serve alcohol
    "Packaged Foods",       # may include haram ingredients
    "Leisure",
    "Hotels & Resorts",     # may have alcohol revenue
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
