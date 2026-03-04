"""
WISS - Excel Output

Generates a multi-sheet Excel workbook with analysis results.
Reuses style constants from the parent excel_writer module.
"""

import logging
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side, numbers
from openpyxl.utils import get_column_letter

from . import config
from .models import PipelineResult, StockCandidate, SectorRanking, CorrelationCheck

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Style constants (matching parent excel_writer.py)
# ---------------------------------------------------------------------------
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
SUBHEADER_FILL = PatternFill("solid", fgColor="D6E4F0")
SUBHEADER_FONT = Font(bold=True, size=11)
TITLE_FONT = Font(bold=True, size=14)
GREEN_FILL = PatternFill("solid", fgColor="C6EFCE")
GREEN_FONT = Font(color="006100")
AMBER_FILL = PatternFill("solid", fgColor="FFEB9C")
AMBER_FONT = Font(color="9C5700")
RED_FILL = PatternFill("solid", fgColor="FFC7CE")
RED_FONT = Font(color="9C0006")
LIGHT_BLUE_FILL = PatternFill("solid", fgColor="DAEEF3")

THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


def _style_header_row(ws, row: int, max_col: int) -> None:
    for col in range(1, max_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
        cell.border = THIN_BORDER


def _auto_width(ws, min_width: int = 12, max_width: int = 40) -> None:
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            val = str(cell.value) if cell.value is not None else ""
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = max(min(max_len + 2, max_width), min_width)


def _stance_fill(stance: str) -> tuple[PatternFill, Font]:
    if stance == "BULLISH":
        return GREEN_FILL, GREEN_FONT
    elif stance == "BEARISH":
        return RED_FILL, RED_FONT
    return AMBER_FILL, AMBER_FONT


def _signal_fill(signal: str) -> tuple[PatternFill, Font]:
    if signal in ("BUY", "Positive", "HALAL", "YES"):
        return GREEN_FILL, GREEN_FONT
    elif signal in ("AVOID", "Negative", "NOT HALAL", "NO"):
        return RED_FILL, RED_FONT
    return AMBER_FILL, AMBER_FONT


# ---------------------------------------------------------------------------
# Sheet 1: Summary Dashboard
# ---------------------------------------------------------------------------
def _write_summary(wb: Workbook, result: PipelineResult, top_n: int = 10) -> None:
    ws = wb.active
    ws.title = "Summary Dashboard"

    w = result.world_view

    # Title
    ws.cell(row=1, column=1, value="WISS Investment Analysis").font = TITLE_FONT
    ws.cell(row=2, column=1, value=f"Run: {result.run_timestamp}")

    # Global stance banner
    row = 4
    ws.cell(row=row, column=1, value="GLOBAL STANCE")
    ws.cell(row=row, column=2, value=w.global_stance)
    fill, font = _stance_fill(w.global_stance)
    ws.cell(row=row, column=2).fill = fill
    ws.cell(row=row, column=2).font = Font(bold=True, size=14, color=font.color)
    ws.cell(row=row, column=3, value=w.global_headline)

    # Region stances
    row = 6
    for name, rs in w.region_stances.items():
        ws.cell(row=row, column=1, value=name)
        ws.cell(row=row, column=2, value=rs.stance)
        fill, font = _stance_fill(rs.stance)
        ws.cell(row=row, column=2).fill = fill
        ws.cell(row=row, column=2).font = font
        ws.cell(row=row, column=3, value=rs.headline)
        row += 1

    # Top picks table
    row += 1
    ws.cell(row=row, column=1, value="TOP STOCK PICKS").font = Font(bold=True, size=12)
    row += 1

    headers = ["Rank", "Ticker", "Company", "Sector", "Halal", "Score", "Action", "Entry", "Stop", "Target"]
    for i, h in enumerate(headers, 1):
        ws.cell(row=row, column=i, value=h)
    _style_header_row(ws, row, len(headers))
    row += 1

    for rank, sc in enumerate(result.stock_candidates[:top_n], 1):
        vals = [
            rank,
            sc.ticker,
            sc.name,
            sc.sector,
            sc.halal.verdict if sc.halal else "N/A",
            sc.composite_score,
            sc.action,
            sc.entry_price,
            sc.stop_loss,
            sc.target_price,
        ]
        for i, v in enumerate(vals, 1):
            cell = ws.cell(row=row, column=i, value=v)
            cell.border = THIN_BORDER
            if i == 7:  # Action
                fill, font = _signal_fill(v)
                cell.fill = fill
                cell.font = font
            elif i == 5:  # Halal
                fill, font = _signal_fill(v)
                cell.fill = fill
                cell.font = font
            elif i in (8, 9, 10) and isinstance(v, (int, float)):
                cell.number_format = '"$"#,##0.00'
        row += 1

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 2: World View
# ---------------------------------------------------------------------------
def _write_world_view(wb: Workbook, result: PipelineResult) -> None:
    ws = wb.create_sheet("World View")
    w = result.world_view

    ws.cell(row=1, column=1, value="World View — Leading Indicators").font = TITLE_FONT
    ws.cell(row=2, column=1, value=f"Global Stance: {w.global_stance} ({w.global_headline})")

    row = 4
    for region_name, rs in w.region_stances.items():
        ws.cell(row=row, column=1, value=region_name).font = Font(bold=True, size=12)
        ws.cell(row=row, column=2, value=rs.stance)
        fill, font = _stance_fill(rs.stance)
        ws.cell(row=row, column=2).fill = fill
        ws.cell(row=row, column=2).font = font
        ws.cell(row=row, column=3, value=rs.headline)
        row += 1

        # Indicators
        headers = ["Indicator", "Latest Value", "Direction", "Signal", "Note"]
        for i, h in enumerate(headers, 1):
            ws.cell(row=row, column=i, value=h)
        _style_header_row(ws, row, len(headers))
        row += 1

        for ind in rs.indicators:
            ws.cell(row=row, column=1, value=ind.name).border = THIN_BORDER
            if ind.latest_value is not None:
                ws.cell(row=row, column=2, value=ind.latest_value).border = THIN_BORDER
                ws.cell(row=row, column=2).number_format = "0.00"
            ws.cell(row=row, column=3, value=ind.direction).border = THIN_BORDER
            ws.cell(row=row, column=4, value=ind.signal).border = THIN_BORDER
            fill, font = _signal_fill("BUY" if ind.signal == "bullish" else "AVOID" if ind.signal == "bearish" else "HOLD")
            ws.cell(row=row, column=4).fill = fill
            ws.cell(row=row, column=4).font = font
            ws.cell(row=row, column=5, value=ind.threshold_note).border = THIN_BORDER
            row += 1

        row += 1

    # ISM summary
    if w.ism_mfg:
        ws.cell(row=row, column=1, value="ISM Manufacturing PMI").font = Font(bold=True)
        ws.cell(row=row, column=2, value=w.ism_mfg.get("headline_pmi"))
        row += 1
    if w.ism_svc:
        ws.cell(row=row, column=1, value="ISM Services PMI").font = Font(bold=True)
        ws.cell(row=row, column=2, value=w.ism_svc.get("headline_pmi"))
        row += 1
    if w.csi_value is not None:
        ws.cell(row=row, column=1, value="UoM Consumer Sentiment").font = Font(bold=True)
        ws.cell(row=row, column=2, value=w.csi_value)
        row += 1
    ws.cell(row=row, column=1, value="Building Permits Direction").font = Font(bold=True)
    ws.cell(row=row, column=2, value=w.building_permits_direction)

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 3: Industry Rankings
# ---------------------------------------------------------------------------
def _write_industry(wb: Workbook, result: PipelineResult) -> None:
    ws = wb.create_sheet("Industry Rankings")
    ind = result.industry_view

    ws.cell(row=1, column=1, value="Industry / Sector Rankings").font = TITLE_FONT
    ws.cell(row=2, column=1, value="ISM industries mapped to GICS sectors, sorted by ranking")

    row = 4
    headers = ["Category", "GICS Sector", "ISM Score", "Signal", "Macro Signals"]
    for i, h in enumerate(headers, 1):
        ws.cell(row=row, column=i, value=h)
    _style_header_row(ws, row, len(headers))
    row += 1

    category_fills = {
        "Very Positive": GREEN_FILL,
        "Slightly Positive": LIGHT_BLUE_FILL,
        "Slightly Negative": AMBER_FILL,
        "Very Negative": RED_FILL,
    }

    for sr in ind.sector_rankings:
        ws.cell(row=row, column=1, value=sr.category).border = THIN_BORDER
        ws.cell(row=row, column=1).fill = category_fills.get(sr.category, AMBER_FILL)
        ws.cell(row=row, column=2, value=sr.gics_sector).border = THIN_BORDER
        ws.cell(row=row, column=3, value=sr.ism_score).border = THIN_BORDER
        ws.cell(row=row, column=3).number_format = "0.0"
        ws.cell(row=row, column=4, value=sr.invest_signal).border = THIN_BORDER
        fill, font = _signal_fill(sr.invest_signal)
        ws.cell(row=row, column=4).fill = fill
        ws.cell(row=row, column=4).font = font
        ws.cell(row=row, column=5, value="; ".join(sr.macro_signals) if sr.macro_signals else "").border = THIN_BORDER
        row += 1

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 4: Stock Screener Results
# ---------------------------------------------------------------------------
def _write_stocks(wb: Workbook, result: PipelineResult) -> None:
    ws = wb.create_sheet("Stock Screener")

    ws.cell(row=1, column=1, value="Stock Screener Results").font = TITLE_FONT
    ws.cell(row=2, column=1, value=f"Showing {len(result.stock_candidates)} candidates sorted by composite score")

    row = 4
    headers = [
        "Rank", "Ticker", "Company", "Sector",
        "P/E", "Fwd P/E", "Beta", "D/E",
        "Halal", "Purification",
        "Sentiment", "Catalysts",
        "RSI(14)", "Trend", "Wk Streak",
        "Entry", "Stop Loss", "Target",
        "Score", "Action",
    ]
    for i, h in enumerate(headers, 1):
        ws.cell(row=row, column=i, value=h)
    _style_header_row(ws, row, len(headers))
    row += 1

    for rank, sc in enumerate(result.stock_candidates, 1):
        f = sc.fundamentals
        h = sc.halal
        s = sc.sentiment
        t = sc.technicals

        vals = [
            rank,
            sc.ticker,
            sc.name,
            sc.sector,
            f.pe_ratio,
            f.forward_pe,
            f.beta,
            f.debt_to_equity,
            h.verdict if h else "N/A",
            h.purification_ratio if h else None,
            s.sentiment_label,
            "; ".join(s.catalysts) if s.catalysts else "",
            t.rsi_14,
            "UP" if t.trend_aligned else "DOWN",
            t.weekly_positive_streak,
            sc.entry_price,
            sc.stop_loss,
            sc.target_price,
            sc.composite_score,
            sc.action,
        ]

        for i, v in enumerate(vals, 1):
            cell = ws.cell(row=row, column=i, value=v)
            cell.border = THIN_BORDER

            # Formatting
            if i in (5, 6, 7, 13) and isinstance(v, (int, float)):
                cell.number_format = "0.00"
            elif i == 8 and isinstance(v, (int, float)):
                cell.number_format = "0.0"
            elif i == 10 and isinstance(v, (int, float)):
                cell.number_format = "0.00%"
            elif i in (16, 17, 18) and isinstance(v, (int, float)):
                cell.number_format = '"$"#,##0.00'
            elif i == 19 and isinstance(v, (int, float)):
                cell.number_format = "0"

            # Color coding
            if i == 9:  # Halal
                fill, font = _signal_fill(v if isinstance(v, str) else "")
                cell.fill = fill
                cell.font = font
            elif i == 11:  # Sentiment
                fill, font = _signal_fill(v if isinstance(v, str) else "")
                cell.fill = fill
                cell.font = font
            elif i == 14:  # Trend
                fill, font = _signal_fill("BUY" if v == "UP" else "AVOID")
                cell.fill = fill
                cell.font = font
            elif i == 20:  # Action
                fill, font = _signal_fill(v if isinstance(v, str) else "")
                cell.fill = fill
                cell.font = font

        row += 1

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 5: Correlation Health
# ---------------------------------------------------------------------------
def _write_correlations(wb: Workbook, result: PipelineResult) -> None:
    ws = wb.create_sheet("Correlation Health")

    ws.cell(row=1, column=1, value="Correlation Validation").font = TITLE_FONT

    healthy = sum(1 for c in result.correlation_checks if c.is_healthy)
    total = len(result.correlation_checks)
    ws.cell(row=2, column=1, value=f"Status: {healthy}/{total} pairs healthy")

    row = 4
    headers = ["Indicator Pair", "Current r", "Avg 12mo r", "Optimal Lag (mo)", "Status", "Commentary"]
    for i, h in enumerate(headers, 1):
        ws.cell(row=row, column=i, value=h)
    _style_header_row(ws, row, len(headers))
    row += 1

    for c in result.correlation_checks:
        ws.cell(row=row, column=1, value=c.pair_name).border = THIN_BORDER
        ws.cell(row=row, column=2, value=c.current_correlation).border = THIN_BORDER
        ws.cell(row=row, column=2).number_format = "0.00"
        ws.cell(row=row, column=3, value=c.avg_12mo_correlation).border = THIN_BORDER
        ws.cell(row=row, column=3).number_format = "0.00"
        ws.cell(row=row, column=4, value=c.optimal_lag_months).border = THIN_BORDER
        status = "HEALTHY" if c.is_healthy else "WARNING"
        ws.cell(row=row, column=5, value=status).border = THIN_BORDER
        fill, font = _signal_fill("BUY" if c.is_healthy else "AVOID")
        ws.cell(row=row, column=5).fill = fill
        ws.cell(row=row, column=5).font = font
        ws.cell(row=row, column=6, value=c.commentary).border = THIN_BORDER
        row += 1

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 6: Methodology
# ---------------------------------------------------------------------------
def _write_methodology(wb: Workbook) -> None:
    ws = wb.create_sheet("Methodology")

    ws.cell(row=1, column=1, value="WISS Methodology Reference").font = TITLE_FONT
    ws.merge_cells("A1:D1")

    content = [
        "",
        "FRAMEWORK: WISS (World, Industry, Stock, Self-control)",
        "A top-down investment approach where macro indicators lead stock markets.",
        "",
        "LAYER 1 — WORLD VIEW (Leading Indicators)",
        "  Fetches macro data from FRED (US, EU, UK, China) and ISM Reports.",
        "  Determines regional stance (BULLISH/NEUTRAL/BEARISH) per country.",
        "  Global stance = weighted average (US=50%, EU=25%, China=15%, UK=10%).",
        "  Key indicators: ISM PMI (>50=expansion), UoM CSI, Building Permits, Conference Board LEI.",
        "",
        "LAYER 2 — INDUSTRY/SECTOR ANALYSIS",
        "  Maps ISM industry rankings to 11 GICS sectors.",
        "  Divides sectors into quartiles: Very Positive / Slightly Positive / Slightly Negative / Very Negative.",
        "  Applies rotation overlays: CSI>80 favors Discretionary, CSI<70 favors Staples, Permits falling penalises Real Estate.",
        "",
        "LAYER 3 — FUNDAMENTAL SCREENING",
        "  Screens S&P 500 stocks in target sectors.",
        "  Hard reject: Beta > 2.0 or Market Cap < $2B.",
        "  Quality score: P/E vs sector avg, Forward P/E growth, D/E < 1.0, Current Ratio > 1.5.",
        "",
        "LAYER 4 — HALAL SCREENING (AAOIFI)",
        "  4-criterion test: Business Activity, Debt Ratio < 30%, Liquid Assets < 30%, Haram Income < 5%.",
        "  Stocks must be HALAL or DOUBTFUL to proceed.",
        "",
        "LAYER 5 — SENTIMENT & CATALYSTS",
        "  Scores news headlines using positive/negative keyword matching.",
        "  Checks analyst consensus and upcoming earnings dates.",
        "  Flags catalysts: earnings within 14 days, analyst upgrades/downgrades.",
        "",
        "LAYER 6 — TECHNICAL ANALYSIS",
        "  RSI(14): overbought >70, oversold <30.",
        "  SMA(20/50/200): trend confirmation (price above SMA50 AND SMA200 = uptrend).",
        "  Weekly positive streak: 3+ consecutive weeks = momentum confirmation.",
        "  Entry: all conditions aligned. Stop Loss: -10%. Target: +30%.",
        "",
        "LAYER 7 — CORRELATION VALIDATION",
        "  Rolling 12-month Pearson correlation with 0-12 month lag analysis.",
        "  Pairs: Mfg Confidence↔S&P500, CSI↔GDP, Building Permits↔Housing, EU ESI↔S&P500.",
        "  Flags correlation < 0.5 as broken relationship.",
        "",
        "COMPOSITE SCORING (0-100)",
        "  World alignment: 0-20 (BULLISH=20, NEUTRAL=10, BEARISH=0)",
        "  Industry rank:   0-20 (Very Positive=20, Slightly Positive=15, Negative=5, Very Negative=0)",
        "  Fundamentals:    0-20 (sub-scores for P/E, Forward P/E, D/E, Current Ratio)",
        "  Halal:           0-15 (HALAL=15, DOUBTFUL=5, NOT HALAL=0)",
        "  Sentiment:       0-10 (Positive=10, Neutral=5, Negative=0)",
        "  Technicals:      0-15 (uptrend=5, good RSI=5, streak>=3=5)",
        "",
        "  BUY: score >= 70  |  WATCH: 50-69  |  AVOID: < 50",
        "",
        "DATA SOURCES",
        "  FRED (Federal Reserve Economic Data) — free API",
        "  Yahoo Finance via yfinance — free",
        "  ISM Report on Business (PDF) — pdfplumber extraction",
        "  S&P 500 list from Wikipedia",
    ]

    for i, line in enumerate(content, 2):
        cell = ws.cell(row=i, column=1, value=line)
        if line and not line.startswith("  "):
            cell.font = Font(bold=True)

    ws.column_dimensions["A"].width = 90


# ---------------------------------------------------------------------------
# Main writer
# ---------------------------------------------------------------------------
def write_workbook(result: PipelineResult, top_n: int = 10) -> Path:
    """Generate the WISS Excel workbook with all 6 sheets."""
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = config.OUTPUT_DIR / config.EXCEL_FILENAME

    wb = Workbook()

    _write_summary(wb, result, top_n=top_n)
    _write_world_view(wb, result)
    _write_industry(wb, result)
    _write_stocks(wb, result)
    _write_correlations(wb, result)
    _write_methodology(wb)

    try:
        wb.save(output_path)
    except PermissionError:
        # File likely open in Excel — save to a timestamped fallback
        from datetime import datetime
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        fallback = output_path.with_stem(f"{output_path.stem}_{ts}")
        logger.warning(
            "Cannot save to %s (file may be open). Saving to %s instead.",
            output_path.name, fallback.name,
        )
        wb.save(fallback)
        output_path = fallback

    logger.info("Excel workbook saved: %s", output_path)
    return output_path
