"""
SABR World Economic View - ISM Report on Business PDF Extractor

Parses ISM Manufacturing/Services Report PDFs to extract:
- Headline PMI value
- Sub-index values (New Orders, Production, Employment, etc.)
- Growth/contraction industry lists with rankings

Uses pdfplumber for text extraction and regex for parsing.
No API key required — pure local PDF processing.
"""

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class ISMReport:
    report_type: str                          # "manufacturing" or "services"
    report_month: int                         # 1-12
    report_year: int
    headline_pmi: float                       # e.g. 50.9
    sub_indices: dict[str, float] = field(default_factory=dict)
    growth_industries: list[str] = field(default_factory=list)
    contraction_industries: list[str] = field(default_factory=list)
    rankings: dict[str, int] = field(default_factory=dict)  # industry -> rank
    # Sub-index industry rankings (New Orders for mfg, Business Activity for svc)
    sub_index_rankings: dict[str, dict[str, int]] = field(default_factory=dict)
    # e.g. {"New Orders": {"Textile Mills": 3, "Wood Products": -2, ...}}


# ---------------------------------------------------------------------------
# PDF text extraction
# ---------------------------------------------------------------------------

def extract_text_from_pdf(path: str | Path, max_pages: int | None = None) -> str:
    """
    Extract text from a PDF using pdfplumber.

    Args:
        path: Path to the PDF file.
        max_pages: Maximum number of pages to read. None = all pages.
    """
    import pdfplumber

    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"ISM PDF not found: {path}")

    text_parts = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages):
            if max_pages is not None and i >= max_pages:
                break
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)

    text = "\n".join(text_parts)
    if not text.strip():
        raise ValueError(
            f"No text extracted from {path}. "
            "ISM PDFs from ismworld.org should be text-based (not scanned images)."
        )

    return text


# ---------------------------------------------------------------------------
# Report type detection
# ---------------------------------------------------------------------------

def detect_report_type(text: str) -> str | None:
    """Detect whether this is a Manufacturing or Services report."""
    text_lower = text.lower()

    # Check for clear Manufacturing indicators
    mfg_signals = [
        "manufacturing pmi",
        "manufacturing ism",
        "ism manufacturing",
        "manufacturing report on business",
        "manufacturing at",
    ]
    svc_signals = [
        "services pmi",
        "services ism",
        "ism services",
        "services report on business",
        "services at",
    ]

    mfg_count = sum(1 for s in mfg_signals if s in text_lower)
    svc_count = sum(1 for s in svc_signals if s in text_lower)

    if mfg_count > svc_count:
        return "manufacturing"
    elif svc_count > mfg_count:
        return "services"
    return None


# ---------------------------------------------------------------------------
# Month/year detection
# ---------------------------------------------------------------------------

_MONTH_PATTERN = "|".join(config.MONTH_NAMES.keys())

def detect_report_month_year(text: str) -> tuple[int, int] | None:
    """
    Extract the report month and year from the PDF text.

    Looks for patterns like:
    - "January 2025 Manufacturing ISM"
    - "Manufacturing PMI® at 50.9% January 2025"
    - "ISM Report On Business® January 2025"
    """
    patterns = [
        # "January 2025 Manufacturing/Services"
        rf'({_MONTH_PATTERN})\s+(\d{{4}})\s+(?:Manufacturing|Services)',
        # "at XX.X% January 2025" or similar
        rf'at\s+[\d.]+\s*%?\s*({_MONTH_PATTERN})\s+(\d{{4}})',
        # "Report On Business® January 2025"
        rf'(?:Report\s+On\s+Business|ROB)[®]*\s+({_MONTH_PATTERN})\s+(\d{{4}})',
        # "January 2025 ISM"
        rf'({_MONTH_PATTERN})\s+(\d{{4}})\s+ISM',
        # Fallback: any "MonthName YYYY" on its own line or near PMI
        rf'({_MONTH_PATTERN})\s+(\d{{4}})',
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            month_str = match.group(1).lower()
            year = int(match.group(2))
            month = config.MONTH_NAMES.get(month_str)
            if month and 2000 <= year <= 2100:
                return month, year

    return None


# ---------------------------------------------------------------------------
# Headline PMI extraction
# ---------------------------------------------------------------------------

def extract_headline_pmi(text: str) -> float | None:
    """
    Extract the headline PMI percentage.

    Looks for patterns like:
    - "Manufacturing PMI® at 50.9%"
    - "Services PMI at 54.1 percent"
    - "registered 50.9 percent"
    """
    patterns = [
        r'(?:Manufacturing|Services)\s+PMI[®]*\s+at\s+([\d.]+)\s*(?:%|percent)',
        r'PMI[®]*\s+(?:at|registered)\s+([\d.]+)\s*(?:%|percent)',
        r'(?:registered|at)\s+([\d.]+)\s*(?:%|percent)',
        r'PMI[®]*\s+(?:of|was|is)\s+([\d.]+)\s*(?:%|percent)',
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            val = float(match.group(1))
            if 0 < val <= 100:
                return val

    return None


# ---------------------------------------------------------------------------
# Sub-index extraction
# ---------------------------------------------------------------------------

_SUB_INDEX_NAMES = [
    "New Orders",
    "Production",
    "Employment",
    "Supplier Deliveries",
    "Inventories",
    "Backlog of Orders",
    "New Export Orders",
    "Imports",
    "Prices",
    # Services-specific
    "Business Activity",
    "Inventory Sentiment",
]

def extract_sub_indices(text: str) -> dict[str, float]:
    """
    Extract sub-index values from the report text.

    Looks for patterns like:
    - "New Orders (56.4%)"
    - "the New Orders Index registered 52.5 percent"
    - "Production at 52.5%"
    """
    results = {}
    for name in _SUB_INDEX_NAMES:
        # Escape for regex
        escaped = re.escape(name)
        patterns = [
            rf'{escaped}\s*(?:Index)?\s*(?:\(|\bat\b|\bregistered\b|\bwas\b)\s*([\d.]+)\s*(?:%|percent|\))',
            rf'{escaped}\s*(?:Index)?\s*[:,]\s*([\d.]+)\s*(?:%|percent)',
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                val = float(match.group(1))
                if 0 < val <= 100:
                    results[name] = val
                    break

    return results


# ---------------------------------------------------------------------------
# Industry list extraction
# ---------------------------------------------------------------------------

def _clean_industry_name(name: str) -> str:
    """Clean up an extracted industry name."""
    # Remove leading/trailing whitespace and punctuation
    name = name.strip().strip(".,;:")
    # Remove leading "and " or "and\n"
    name = re.sub(r'^and\s+', '', name, flags=re.IGNORECASE)
    # Collapse whitespace
    name = re.sub(r'\s+', ' ', name)
    return name.strip()


def extract_industry_lists(text: str, report_type: str) -> tuple[list[str], list[str]]:
    """
    Extract the growth and contraction industry lists from the report.

    ISM reports list industries in a specific sentence format:
    "The eight manufacturing industries reporting growth in January
    — listed in order — are: Textile Mills; Primary Metals; ... and Machinery."

    Returns (growth_list, contraction_list) where each list is ordered
    as they appear in the report (most growth/contraction first).
    """
    growth = _extract_industry_list(text, "growth", report_type)
    contraction = _extract_industry_list(text, "contraction", report_type)
    return growth, contraction


# Sub-index names that have their own industry ranking sections in the PDF.
# Manufacturing: New Orders, Production, Employment, Supplier Deliveries, etc.
# Services: Business Activity, New Orders, Supplier Deliveries, etc.
_SUB_INDEX_SECTION_NAMES = [
    "New Orders",
    "Production",
    "Employment",
    "Supplier Deliveries",
    "Inventories",
    "Backlog of Orders",
    "New Export Orders",
    "Imports",
    "Prices",
    "Business Activity",
    "Inventory Sentiment",
]


def _find_sub_index_sections(full_text: str) -> dict[str, str]:
    """
    Split the full PDF text into sections by sub-index name.

    Each sub-index section in the ISM PDF starts with a heading like
    "NEW ORDERS" (standalone) or "New Orders Index registered 55.1 percent".
    The heading is followed by industry growth/contraction lists.

    Returns dict mapping sub-index name -> section text.
    """
    # Normalize for matching
    normalized = re.sub(r'\n', ' ', full_text)
    normalized = re.sub(r'\s+', ' ', normalized)

    # Build a list of all section heading positions.
    # A section heading is: the sub-index name followed by "Index" and/or
    # a percentage reading — NOT the name embedded inside a sentence like
    # "reporting growth in new orders".
    heading_positions: list[tuple[int, str]] = []

    for name in _SUB_INDEX_SECTION_NAMES:
        escaped = re.escape(name)
        # Patterns that match section headings (not inline mentions):
        heading_patterns = [
            # "New Orders Index registered 55.1 percent"
            rf'{escaped}\s+Index\s+(?:registered|at|was)',
            # "NEW ORDERS" as standalone heading (preceded by period/space, not "in")
            rf'(?<![Ii]n\s)(?<![Ff]or\s){escaped}\s*(?:Index\s)',
            # "New Orders" followed by ISM's possessive (section opener)
            rf"ISM.s\s+{escaped}\s+Index",
        ]
        for pattern in heading_patterns:
            for match in re.finditer(pattern, normalized, re.IGNORECASE):
                heading_positions.append((match.start(), name))

    if not heading_positions:
        return {}

    # Sort by position in text
    heading_positions.sort(key=lambda x: x[0])

    # Deduplicate: if same sub-index appears multiple times, use the LAST one
    # (the dedicated section comes after the summary)
    last_pos: dict[str, int] = {}
    for pos, name in heading_positions:
        last_pos[name] = pos

    # Build final sorted list of (position, name) using last occurrences
    final_headings = sorted(
        [(pos, name) for name, pos in last_pos.items()],
        key=lambda x: x[0],
    )

    # Extract section text between consecutive headings
    sections = {}
    for i, (pos, name) in enumerate(final_headings):
        # Section ends at the next heading or 3000 chars, whichever is first
        if i + 1 < len(final_headings):
            next_pos = final_headings[i + 1][0]
        else:
            next_pos = len(normalized)
        section_end = min(next_pos, pos + 3000)
        section_text = normalized[pos:section_end]
        if section_text.strip():
            sections[name] = section_text

    return sections


def extract_sub_index_industry_lists(
    full_text: str,
    report_type: str,
    sub_index_names: list[str],
) -> dict[str, tuple[list[str], list[str]]]:
    """
    Extract growth/contraction industry lists for each sub-index section.

    Args:
        full_text: Full PDF text (all pages).
        report_type: "manufacturing" or "services".
        sub_index_names: Which sub-indices to extract (e.g. ["New Orders"]).

    Returns:
        Dict mapping sub-index name -> (growth_list, contraction_list).
    """
    sections = _find_sub_index_sections(full_text)
    results = {}

    for name in sub_index_names:
        section_text = sections.get(name)
        if not section_text:
            logger.debug("  No section found for sub-index: %s", name)
            continue

        growth = _extract_industry_list(section_text, "growth", report_type)
        contraction = _extract_industry_list(section_text, "contraction", report_type)

        if growth or contraction:
            results[name] = (growth, contraction)
            logger.info(
                "  %s sub-index: %d growth, %d contraction",
                name, len(growth), len(contraction),
            )

    return results


def _extract_industry_list(text: str, status: str, report_type: str) -> list[str]:
    """
    Extract a single industry list (growth or contraction) from the text.
    Uses multiple regex patterns with fallback.
    """
    sector_word = "manufacturing" if report_type == "manufacturing" else "services"

    # Normalize the text slightly for matching — collapse some whitespace
    # but preserve the structure
    normalized = re.sub(r'\n', ' ', text)
    normalized = re.sub(r'\s+', ' ', normalized)

    patterns = [
        # Pattern 1: "N industries reporting growth ... are: List."
        rf'(?:\d+|[A-Za-z]+)\s+(?:{sector_word}\s+)?industr(?:y|ies)\s+report(?:ing|ed)\s+{status}'
        rf'[^:]*?(?:—[^—]*—\s*)?(?:is|are)\s*:\s*(.*?)\.',

        # Pattern 2: "industries reporting growth ... include: List."
        rf'industr(?:y|ies)\s+(?:that\s+)?report(?:ing|ed)\s+{status}'
        rf'[^:]*?(?:include|are|is)\s*:\s*(.*?)\.',

        # Pattern 3: "reporting growth are: List."
        rf'reporting\s+{status}\s+(?:in\s+\w+\s+)?(?:—[^—]*—\s*)?(?:are|is|include)\s*:\s*(.*?)\.',

        # Pattern 4: Broader — look for "growth" near a colon-delimited list
        rf'{status}\s+[^.]*?(?:are|is|include)\s*:\s*(.*?)\.',
    ]

    for pattern in patterns:
        match = re.search(pattern, normalized, re.IGNORECASE)
        if match:
            raw_list = match.group(1)
            industries = _split_industry_list(raw_list)
            if industries:
                logger.debug("Extracted %d %s industries with pattern", len(industries), status)
                return industries

    logger.debug("No %s industries found in text", status)
    return []


def _split_industry_list(raw: str) -> list[str]:
    """
    Split a raw industry list string into individual industry names.

    ISM uses semicolons as delimiters:
    "Textile Mills; Primary Metals; Paper Products; ... and Machinery"
    """
    # First try semicolons (most common in ISM reports)
    if ";" in raw:
        parts = raw.split(";")
    else:
        # Fallback: split on commas, but be careful with industry names
        # that contain commas (e.g., "Apparel, Leather & Allied Products")
        # Use a smarter split: only split on commas NOT followed by typical
        # continuation words
        parts = re.split(r',\s*(?=[A-Z])', raw)

    industries = []
    for part in parts:
        name = _clean_industry_name(part)
        if name and len(name) > 2:  # skip empty or too-short fragments
            industries.append(name)

    return industries


# ---------------------------------------------------------------------------
# Fuzzy matching to canonical industry names
# ---------------------------------------------------------------------------

def fuzzy_match_industry(name: str, canonical_list: list[str]) -> str | None:
    """
    Match an extracted industry name to its canonical name from config.py.

    Strategy (most to least strict):
    1. Exact match (case-insensitive)
    2. Substring match (extracted name contained in canonical or vice versa)
    3. Token overlap (shared significant words)
    """
    name_lower = name.lower().strip()

    # 1. Exact match
    for canonical in canonical_list:
        if name_lower == canonical.lower():
            return canonical

    # 2. Substring match
    for canonical in canonical_list:
        canonical_lower = canonical.lower()
        if name_lower in canonical_lower or canonical_lower in name_lower:
            return canonical

    # 3. Token overlap — require significant shared words
    stop_words = {"&", "and", "the", "of", "in", "a", "an", "for", "on", "to", "products"}
    name_tokens = {w.lower() for w in re.split(r'[\s,&]+', name) if len(w) > 2} - stop_words

    best_match = None
    best_overlap = 0
    for canonical in canonical_list:
        canonical_tokens = {w.lower() for w in re.split(r'[\s,&]+', canonical) if len(w) > 2} - stop_words
        overlap = len(name_tokens & canonical_tokens)
        if overlap > best_overlap:
            best_overlap = overlap
            best_match = canonical

    # Require at least 1 significant token overlap
    if best_overlap >= 1:
        return best_match

    return None


# ---------------------------------------------------------------------------
# Ranking computation
# ---------------------------------------------------------------------------

def compute_rankings(
    growth: list[str],
    contraction: list[str],
    all_industries: list[str],
) -> dict[str, int]:
    """
    Assign numeric rankings to industries.

    Growth industries (listed most-to-least growth):
      +N (first/most) to +1 (last/least)
    Contraction industries (listed most-to-least contraction):
      -1 (least contraction) to -N (most contraction)
    Industries in neither list: 0 (no change)

    Returns dict mapping canonical industry name -> rank.
    """
    rankings = {}

    # Growth: first in list = most growth = highest positive number
    n_growth = len(growth)
    for i, name in enumerate(growth):
        matched = fuzzy_match_industry(name, all_industries)
        if matched:
            rankings[matched] = n_growth - i  # first = +N, last = +1
        else:
            logger.warning("  Could not match growth industry: '%s'", name)

    # Contraction: first in list = most contraction = most negative
    n_contraction = len(contraction)
    for i, name in enumerate(contraction):
        matched = fuzzy_match_industry(name, all_industries)
        if matched:
            rankings[matched] = -(n_contraction - i)  # first = -N, last = -1
        else:
            logger.warning("  Could not match contraction industry: '%s'", name)

    # No change = 0
    for industry in all_industries:
        if industry not in rankings:
            rankings[industry] = 0

    return rankings


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _validate_report(report: ISMReport, all_industries: list[str]) -> list[str]:
    """Run validation checks on the parsed report. Returns list of warnings."""
    warnings = []

    if report.headline_pmi is not None and not (0 < report.headline_pmi <= 100):
        warnings.append(f"PMI value {report.headline_pmi} outside expected 0-100 range")

    ranked = [k for k, v in report.rankings.items() if v != 0]
    if len(ranked) > len(all_industries):
        warnings.append(
            f"More ranked industries ({len(ranked)}) than expected ({len(all_industries)})"
        )

    # Check for duplicates
    growth_set = set()
    for ind in report.growth_industries:
        matched = fuzzy_match_industry(ind, all_industries)
        if matched and matched in growth_set:
            warnings.append(f"Duplicate growth industry: {matched}")
        if matched:
            growth_set.add(matched)

    contraction_set = set()
    for ind in report.contraction_industries:
        matched = fuzzy_match_industry(ind, all_industries)
        if matched and matched in contraction_set:
            warnings.append(f"Duplicate contraction industry: {matched}")
        if matched:
            contraction_set.add(matched)

    overlap = growth_set & contraction_set
    if overlap:
        warnings.append(f"Industries in both growth and contraction: {overlap}")

    return warnings


# ---------------------------------------------------------------------------
# Master parse function
# ---------------------------------------------------------------------------

def parse_ism_pdf(path: str | Path, type_hint: str | None = None) -> ISMReport:
    """
    Parse an ISM Report on Business PDF and return structured data.

    Args:
        path: Path to the ISM PDF file.
        type_hint: Optional "manufacturing" or "services". If None, auto-detected.

    Returns:
        ISMReport with extracted data and computed rankings.
    """
    path = Path(path)
    logger.info("Parsing ISM PDF: %s", path.name)

    # Step 1: Extract text — first 3 pages for headline, full text for sub-indices
    headline_text = extract_text_from_pdf(path, max_pages=3)
    full_text = extract_text_from_pdf(path)
    logger.info("  Extracted %d chars (headline), %d chars (full)", len(headline_text), len(full_text))

    # Step 2: Detect report type
    report_type = type_hint or detect_report_type(headline_text)
    if not report_type:
        raise ValueError(
            f"Could not determine report type from {path.name}. "
            "Use --ism-mfg or --ism-svc to specify explicitly."
        )
    logger.info("  Report type: %s", report_type)

    # Step 3: Detect month/year
    month_year = detect_report_month_year(headline_text)
    if not month_year:
        raise ValueError(f"Could not detect report month/year from {path.name}")
    month, year = month_year
    logger.info("  Report period: %d/%d", month, year)

    # Step 4: Extract headline PMI
    pmi = extract_headline_pmi(headline_text)
    if pmi is not None:
        logger.info("  Headline PMI: %.1f%%", pmi)
    else:
        logger.warning("  Could not extract headline PMI")

    # Step 5: Extract sub-index values
    sub_indices = extract_sub_indices(full_text)
    if sub_indices:
        logger.info("  Sub-indices: %s", ", ".join(f"{k}={v}" for k, v in sub_indices.items()))

    # Step 6: Extract headline industry lists (from first 3 pages only)
    all_industries = (
        config.ISM_MFG_INDUSTRIES if report_type == "manufacturing"
        else config.ISM_SVC_INDUSTRIES
    )
    growth, contraction = extract_industry_lists(headline_text, report_type)
    logger.info("  PMI Growth industries: %d", len(growth))
    logger.info("  PMI Contraction industries: %d", len(contraction))

    # Step 7: Compute headline rankings
    rankings = compute_rankings(growth, contraction, all_industries)

    # Step 8: Extract sub-index industry rankings from full text
    # Manufacturing key sub-index: New Orders
    # Services key sub-index: Business Activity
    target_sub_indices = (
        ["New Orders"] if report_type == "manufacturing"
        else ["Business Activity"]
    )
    sub_index_lists = extract_sub_index_industry_lists(
        full_text, report_type, target_sub_indices,
    )

    sub_index_rankings = {}
    for sub_name, (sub_growth, sub_contraction) in sub_index_lists.items():
        sub_index_rankings[sub_name] = compute_rankings(
            sub_growth, sub_contraction, all_industries,
        )

    # Step 9: Build report
    report = ISMReport(
        report_type=report_type,
        report_month=month,
        report_year=year,
        headline_pmi=pmi or 0.0,
        sub_indices=sub_indices,
        growth_industries=growth,
        contraction_industries=contraction,
        rankings=rankings,
        sub_index_rankings=sub_index_rankings,
    )

    # Step 10: Validate
    warnings = _validate_report(report, all_industries)
    for w in warnings:
        logger.warning("  Validation: %s", w)

    return report
