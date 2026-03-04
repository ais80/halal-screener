"""
SABR World Economic View - Excel Writer

Generates "World Economic View.xlsx" with 8 sheets matching SABR/WISS methodology.
"""

import logging
from datetime import datetime

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import (
    Alignment, Border, Font, PatternFill, Side, numbers,
)
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import CellIsRule

import config
from analysis import RegionStance, IndicatorReading

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Style constants
# ---------------------------------------------------------------------------
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
SUBHEADER_FILL = PatternFill("solid", fgColor="D6E4F0")
SUBHEADER_FONT = Font(name="Calibri", bold=True, size=10)
DATA_FONT = Font(name="Calibri", size=10)
TITLE_FONT = Font(name="Calibri", bold=True, size=14)
SUBTITLE_FONT = Font(name="Calibri", bold=True, size=12, color="1F4E79")

GREEN_FILL = PatternFill("solid", fgColor="C6EFCE")
AMBER_FILL = PatternFill("solid", fgColor="FFEB9C")
RED_FILL = PatternFill("solid", fgColor="FFC7CE")

GREEN_FONT = Font(name="Calibri", bold=True, color="006100")
AMBER_FONT = Font(name="Calibri", bold=True, color="9C6500")
RED_FONT = Font(name="Calibri", bold=True, color="9C0006")

THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT_WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _style_header_row(ws, row: int, max_col: int):
    """Apply header styling to a row."""
    for col in range(1, max_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = CENTER
        cell.border = THIN_BORDER


def _style_subheader_row(ws, row: int, max_col: int):
    """Apply subheader styling."""
    for col in range(1, max_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = SUBHEADER_FILL
        cell.font = SUBHEADER_FONT
        cell.alignment = CENTER
        cell.border = THIN_BORDER


def _style_data_cell(ws, row: int, col: int):
    cell = ws.cell(row=row, column=col)
    cell.font = DATA_FONT
    cell.border = THIN_BORDER
    cell.alignment = CENTER


def _stance_fill(stance: str) -> tuple[PatternFill, Font]:
    """Return fill+font for a stance."""
    s = stance.upper()
    if s == "BULLISH" or s == "GREEN":
        return GREEN_FILL, GREEN_FONT
    elif s == "BEARISH" or s == "RED":
        return RED_FILL, RED_FONT
    return AMBER_FILL, AMBER_FONT


def _signal_fill(signal: str) -> tuple[PatternFill, Font]:
    if signal == "bullish":
        return GREEN_FILL, GREEN_FONT
    elif signal == "bearish":
        return RED_FILL, RED_FONT
    return AMBER_FILL, AMBER_FONT


def _write_title(ws, row: int, title: str):
    cell = ws.cell(row=row, column=1, value=title)
    cell.font = TITLE_FONT


def _auto_width(ws, min_width: int = 12, max_width: int = 30):
    """Auto-fit column widths."""
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        width = min(max(max_len + 2, min_width), max_width)
        ws.column_dimensions[col_letter].width = width


# ---------------------------------------------------------------------------
# Sheet 1: Summary Dashboard
# ---------------------------------------------------------------------------

def _write_summary_dashboard(wb: Workbook, analysis: dict):
    ws = wb.active
    ws.title = "Summary Dashboard"
    ws.sheet_properties.tabColor = "1F4E79"

    _write_title(ws, 1, "SABR World Economic View - Summary Dashboard")
    ws.cell(row=2, column=1, value=f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}").font = DATA_FONT

    # Global stance banner
    g = analysis.get("global", {})
    row = 4
    ws.cell(row=row, column=1, value="GLOBAL STANCE").font = SUBTITLE_FONT
    cell = ws.cell(row=row, column=2, value=g.get("stance", "N/A"))
    fill, font = _stance_fill(g.get("stance", "NEUTRAL"))
    cell.fill = fill
    cell.font = font
    cell.alignment = CENTER
    cell.border = THIN_BORDER
    ws.cell(row=row, column=3, value=g.get("headline", "")).font = DATA_FONT

    # Region breakdown
    row = 6
    headers = ["Region", "Stance", "Signal Color", "Headline", "Key Indicators"]
    for c, h in enumerate(headers, 1):
        ws.cell(row=row, column=c, value=h)
    _style_header_row(ws, row, len(headers))

    regions = analysis.get("regions", {})
    for region_name in ["US", "EU", "UK", "China"]:
        rs = regions.get(region_name)
        if rs is None:
            continue
        row += 1
        ws.cell(row=row, column=1, value=rs.region).font = Font(name="Calibri", bold=True, size=10)
        ws.cell(row=row, column=1).border = THIN_BORDER

        cell = ws.cell(row=row, column=2, value=rs.stance)
        fill, font = _stance_fill(rs.stance)
        cell.fill = fill
        cell.font = font
        cell.alignment = CENTER
        cell.border = THIN_BORDER

        cell = ws.cell(row=row, column=3, value=rs.color.upper())
        cell.fill = fill
        cell.font = font
        cell.alignment = CENTER
        cell.border = THIN_BORDER

        ws.cell(row=row, column=4, value=rs.headline).font = DATA_FONT
        ws.cell(row=row, column=4).border = THIN_BORDER

        # Key indicators summary
        key_notes = "; ".join(i.threshold_note for i in rs.indicators[:4] if i.threshold_note)
        ws.cell(row=row, column=5, value=key_notes).font = DATA_FONT
        ws.cell(row=row, column=5).border = THIN_BORDER
        ws.cell(row=row, column=5).alignment = LEFT_WRAP

    # Threshold legend
    row += 3
    ws.cell(row=row, column=1, value="Threshold Reference").font = SUBTITLE_FONT
    row += 1
    legends = [
        ("ISM PMI", "> 50 = expansion  |  < 50 = contraction"),
        ("UoM CSI", "> 80 = bullish  |  70-80 = neutral  |  60-70 = bearish  |  < 60 = very bearish"),
        ("EU ESI", "> 100 = above trend  |  < 100 = below trend"),
        ("Building Permits", "Rising = confidence  |  Falling = caution"),
    ]
    for indicator, desc in legends:
        ws.cell(row=row, column=1, value=indicator).font = Font(name="Calibri", bold=True, size=10)
        ws.cell(row=row, column=2, value=desc).font = DATA_FONT
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=5)
        row += 1

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 2: World GDP View (mirrors 3.1)
# ---------------------------------------------------------------------------

def _write_world_gdp_view(wb: Workbook, datasets: dict, analysis: dict):
    ws = wb.create_sheet("World GDP View")
    ws.sheet_properties.tabColor = "2E75B6"

    _write_title(ws, 1, "World GDP View by Region (mirrors 3.1)")
    ws.cell(row=2, column=1, value="Where the economy has come from, where it is today, and where it's heading").font = DATA_FONT

    variables = ["GDP Growth", "Inflation (CPI YoY)", "Interest Rates", "Unemployment", "Consumer Sentiment"]
    time_horizons = ["Where it has come from (10yr)", "Where it is today (12mo)", "Where it will be in 12mo"]

    # Map of data lookups: (region, variable) -> column name in datasets
    data_map = {
        ("US", "GDP Growth"):           ("us", "GDP Growth (QoQ Ann.)"),
        ("US", "Inflation (CPI YoY)"):  ("us", "CPI YoY %"),
        ("US", "Interest Rates"):       ("us", "Fed Funds Rate"),
        ("US", "Unemployment"):         ("us", "Unemployment Rate"),
        ("US", "Consumer Sentiment"):   ("us", "UoM Consumer Sentiment"),
        ("UK", "GDP Growth"):           ("uk", "UK GDP Growth"),
        ("UK", "Inflation (CPI YoY)"):  ("uk", "UK CPI YoY"),
        ("UK", "Interest Rates"):       ("uk", "UK Bank Rate"),
        ("UK", "Unemployment"):         ("uk", "UK Unemployment"),
        ("China", "GDP Growth"):        ("china", "China GDP (current USD)"),
        ("China", "Inflation (CPI YoY)"):("china", "China CPI YoY %"),
    }

    row = 4
    for region in ["US", "EU", "UK", "China"]:
        # Region header
        ws.cell(row=row, column=1, value=region).font = SUBTITLE_FONT
        rs = analysis.get("regions", {}).get(region)
        if rs:
            cell = ws.cell(row=row, column=2, value=f"Stance: {rs.stance}")
            fill, font = _stance_fill(rs.stance)
            cell.fill = fill
            cell.font = font
            cell.border = THIN_BORDER

        row += 1
        # Sub-headers
        headers = ["Variable"] + time_horizons + ["Commentary"]
        for c, h in enumerate(headers, 1):
            ws.cell(row=row, column=c, value=h)
        _style_header_row(ws, row, len(headers))

        for var in variables:
            row += 1
            ws.cell(row=row, column=1, value=var).font = Font(name="Calibri", bold=True, size=10)
            ws.cell(row=row, column=1).border = THIN_BORDER

            key = (region, var)
            if key in data_map:
                ds_key, col_name = data_map[key]
                df = datasets.get(ds_key)
                if df is not None and col_name in df.columns:
                    series = df[col_name].dropna()
                    if not series.empty:
                        # "Where it is today" = latest value
                        ws.cell(row=row, column=3, value=round(float(series.iloc[-1]), 2))
                        _style_data_cell(ws, row, 3)

                        # "Where it has come from" = value from ~2 years ago or earliest
                        if len(series) > 12:
                            ws.cell(row=row, column=2, value=round(float(series.iloc[0]), 2))
                        _style_data_cell(ws, row, 2)

            # "Where it will be" and "Commentary" = blank for manual entry
            for c in [4, 5]:
                _style_data_cell(ws, row, c)
                ws.cell(row=row, column=c).alignment = LEFT_WRAP

        row += 2  # gap between regions

    # S&P 500 vs GDP correlation note
    row += 1
    ws.cell(row=row, column=1, value="S&P 500 vs GDP Correlation").font = SUBTITLE_FONT
    row += 1
    ws.cell(row=row, column=1, value="Historical: S&P predicts GDP direction ~68% of the time. Both rise together 64%, both fall together 4%.").font = DATA_FONT
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)

    sp = datasets.get("sp500")
    if sp is not None and "S&P 500 Close" in sp.columns:
        row += 1
        latest = sp["S&P 500 Close"].dropna()
        if not latest.empty:
            ws.cell(row=row, column=1, value=f"S&P 500 Latest: {latest.iloc[-1]:,.0f}").font = DATA_FONT
        if "S&P 500 QoQ %" in sp.columns:
            qoq = sp["S&P 500 QoQ %"].dropna()
            if not qoq.empty:
                ws.cell(row=row, column=2, value=f"QoQ Return: {qoq.iloc[-1]:+.1f}%").font = DATA_FONT

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 3: US Leading Indicators (24-month history)
# ---------------------------------------------------------------------------

def _write_us_indicators(wb: Workbook, datasets: dict, analysis: dict):
    ws = wb.create_sheet("US Leading Indicators")
    ws.sheet_properties.tabColor = "548235"

    _write_title(ws, 1, "US Leading Indicators - Monthly History (mirrors 4.1)")

    us = datasets.get("us")
    if us is None or us.empty:
        ws.cell(row=3, column=1, value="No US data available").font = DATA_FONT
        return

    # Select columns to display
    display_cols = [c for c in us.columns if c != "CPI (All Urban)"]

    # Write date headers
    row = 3
    ws.cell(row=row, column=1, value="Indicator")
    ws.cell(row=row, column=2, value="Signal")
    ws.cell(row=row, column=3, value="Latest")
    ws.cell(row=row, column=4, value="Prev")
    ws.cell(row=row, column=5, value="Direction")

    # Monthly columns
    # Get all unique dates across all series, sorted, last 24
    all_dates = us.index.unique().sort_values()
    recent_dates = all_dates[-min(24, len(all_dates)):]

    for i, dt in enumerate(recent_dates):
        ws.cell(row=row, column=6 + i, value=dt.strftime("%b %Y") if hasattr(dt, "strftime") else str(dt))

    _style_header_row(ws, row, 5 + len(recent_dates))

    # Write indicator rows
    us_stance = analysis.get("regions", {}).get("US")
    indicator_map = {}
    if us_stance:
        indicator_map = {ind.name: ind for ind in us_stance.indicators}

    for col_name in display_cols:
        row += 1
        ws.cell(row=row, column=1, value=col_name).font = Font(name="Calibri", bold=True, size=10)
        ws.cell(row=row, column=1).border = THIN_BORDER

        ind = indicator_map.get(col_name)
        if ind:
            # Signal cell with color
            cell = ws.cell(row=row, column=2, value=ind.signal.upper())
            fill, font = _signal_fill(ind.signal)
            cell.fill = fill
            cell.font = font
            cell.alignment = CENTER
            cell.border = THIN_BORDER

            if ind.latest_value is not None:
                ws.cell(row=row, column=3, value=round(ind.latest_value, 2))
            if ind.prev_value is not None:
                ws.cell(row=row, column=4, value=round(ind.prev_value, 2))
            ws.cell(row=row, column=5, value=ind.direction).font = DATA_FONT
        else:
            series = us[col_name].dropna()
            if not series.empty:
                ws.cell(row=row, column=3, value=round(float(series.iloc[-1]), 2))
                if len(series) >= 2:
                    ws.cell(row=row, column=4, value=round(float(series.iloc[-2]), 2))

        for c in range(2, 6):
            _style_data_cell(ws, row, c)

        # Monthly data
        series = us[col_name]
        for i, dt in enumerate(recent_dates):
            val = series.get(dt)
            if pd.notna(val):
                ws.cell(row=row, column=6 + i, value=round(float(val), 2))
            _style_data_cell(ws, row, 6 + i)

    # Conditional formatting for PMI columns (>=50 green, <50 red)
    pmi_rows = []
    r = 3
    for col_name in display_cols:
        r += 1
        if "PMI" in col_name or "New Orders" in col_name:
            pmi_rows.append(r)

    data_range_end = 5 + len(recent_dates)
    for pmi_row in pmi_rows:
        rng = f"{get_column_letter(6)}{pmi_row}:{get_column_letter(data_range_end)}{pmi_row}"
        ws.conditional_formatting.add(rng, CellIsRule(
            operator="greaterThanOrEqual", formula=["50"],
            fill=GREEN_FILL, font=GREEN_FONT))
        ws.conditional_formatting.add(rng, CellIsRule(
            operator="lessThan", formula=["50"],
            fill=RED_FILL, font=RED_FONT))

    _auto_width(ws, min_width=10)


# ---------------------------------------------------------------------------
# Sheet 4: US Industry Rankings (template)
# ---------------------------------------------------------------------------

def _write_industry_rankings(wb: Workbook, ism_data: dict | None = None):
    ws = wb.create_sheet("US Industry Rankings")
    ws.sheet_properties.tabColor = "BF8F00"

    _write_title(ws, 1, "US Manufacturing PMI Industry Rankings (mirrors 4.1)")

    # Update subtitle based on whether we have ISM data
    mfg_reports = (ism_data or {}).get("manufacturing", [])
    svc_reports = (ism_data or {}).get("services", [])
    has_data = bool(mfg_reports or svc_reports)
    if has_data:
        ws.cell(row=2, column=1,
                value="Auto-populated from ISM PDFs. Remaining months can be entered manually.").font = DATA_FONT
    else:
        ws.cell(row=2, column=1,
                value="Enter rankings manually from ISM Report. See 'ISM Instructions' sheet for how.").font = DATA_FONT

    row = 4
    # Headers: Industry | Jan | Feb | ... | Dec | Avg
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    headers = ["Industry"] + months + ["Avg Rank"]
    for c, h in enumerate(headers, 1):
        ws.cell(row=row, column=c, value=h)
    _style_header_row(ws, row, len(headers))

    # Build lookup: industry -> {month_num: rank} from manufacturing reports
    mfg_lookup = _build_ism_lookup(mfg_reports)

    # Manufacturing industries
    for ind in config.ISM_MFG_INDUSTRIES:
        row += 1
        ws.cell(row=row, column=1, value=ind).font = DATA_FONT
        ws.cell(row=row, column=1).border = THIN_BORDER
        for c in range(2, len(headers) + 1):
            _style_data_cell(ws, row, c)

        # Populate from ISM data
        if ind in mfg_lookup:
            for month_num, rank in mfg_lookup[ind].items():
                col = month_num + 1  # month 1 (Jan) -> column B (2)
                ws.cell(row=row, column=col, value=rank)

        # Avg formula
        avg_cell = ws.cell(row=row, column=len(headers))
        avg_cell.value = f"=IF(COUNT(B{row}:M{row})>0,AVERAGE(B{row}:M{row}),\"\")"

    # Conditional formatting: positive = green, negative = red
    data_start_row = 5
    data_end_row = 4 + len(config.ISM_MFG_INDUSTRIES)
    rng = f"B{data_start_row}:M{data_end_row}"
    ws.conditional_formatting.add(rng, CellIsRule(
        operator="greaterThan", formula=["0"],
        fill=GREEN_FILL, font=GREEN_FONT))
    ws.conditional_formatting.add(rng, CellIsRule(
        operator="lessThan", formula=["0"],
        fill=RED_FILL, font=RED_FONT))

    # Manufacturing New Orders section
    row = _write_sub_index_section(
        ws, row, "NEW ORDERS", "New Orders",
        config.ISM_MFG_INDUSTRIES, mfg_reports, headers,
    )

    # Services section
    row += 3
    ws.cell(row=row, column=1, value="US Services PMI Industry Rankings").font = SUBTITLE_FONT
    row += 1
    for c, h in enumerate(headers, 1):
        ws.cell(row=row, column=c, value=h)
    _style_header_row(ws, row, len(headers))

    # Build lookup for services
    svc_lookup = _build_ism_lookup(svc_reports)

    svc_start = row + 1
    for ind in config.ISM_SVC_INDUSTRIES:
        row += 1
        ws.cell(row=row, column=1, value=ind).font = DATA_FONT
        ws.cell(row=row, column=1).border = THIN_BORDER
        for c in range(2, len(headers) + 1):
            _style_data_cell(ws, row, c)

        # Populate from ISM data
        if ind in svc_lookup:
            for month_num, rank in svc_lookup[ind].items():
                col = month_num + 1
                ws.cell(row=row, column=col, value=rank)

        avg_cell = ws.cell(row=row, column=len(headers))
        avg_cell.value = f"=IF(COUNT(B{row}:M{row})>0,AVERAGE(B{row}:M{row}),\"\")"

    svc_end = row
    rng2 = f"B{svc_start}:M{svc_end}"
    ws.conditional_formatting.add(rng2, CellIsRule(
        operator="greaterThan", formula=["0"],
        fill=GREEN_FILL, font=GREEN_FONT))
    ws.conditional_formatting.add(rng2, CellIsRule(
        operator="lessThan", formula=["0"],
        fill=RED_FILL, font=RED_FONT))

    # Services Business Activity section
    row = _write_sub_index_section(
        ws, row, "BUSINESS ACTIVITY", "Business Activity",
        config.ISM_SVC_INDUSTRIES, svc_reports, headers,
    )

    # Ranking instructions
    row += 3
    ws.cell(row=row, column=1, value="Ranking Methodology:").font = SUBTITLE_FONT
    instructions = [
        "+XX to +1 = Growth (highest growth industry = highest positive number)",
        "0 = Neutral / no change",
        "-1 to -XX = Contraction (worst contraction = most negative number)",
        "Sort by latest month to see which industries are leading/lagging",
    ]
    for instr in instructions:
        row += 1
        ws.cell(row=row, column=1, value=instr).font = DATA_FONT
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)

    _auto_width(ws)


def _write_sub_index_section(
    ws, current_row: int, title: str, sub_index_key: str,
    industries: list[str], reports: list[dict], headers: list[str],
) -> int:
    """
    Write a sub-index industry ranking section (e.g. NEW ORDERS, BUSINESS ACTIVITY).

    Returns the last row written.
    """
    row = current_row + 3
    ws.cell(row=row, column=1, value=title).font = SUBTITLE_FONT
    row += 1
    for c, h in enumerate(headers, 1):
        ws.cell(row=row, column=c, value=h)
    _style_header_row(ws, row, len(headers))

    # Build lookup from sub_index_rankings
    sub_lookup = _build_ism_sub_index_lookup(reports, sub_index_key)

    section_start = row + 1
    for ind in industries:
        row += 1
        ws.cell(row=row, column=1, value=ind).font = DATA_FONT
        ws.cell(row=row, column=1).border = THIN_BORDER
        for c in range(2, len(headers) + 1):
            _style_data_cell(ws, row, c)

        if ind in sub_lookup:
            for month_num, rank in sub_lookup[ind].items():
                col = month_num + 1
                ws.cell(row=row, column=col, value=rank)

        avg_cell = ws.cell(row=row, column=len(headers))
        avg_cell.value = f"=IF(COUNT(B{row}:M{row})>0,AVERAGE(B{row}:M{row}),\"\")"

    section_end = row
    rng = f"B{section_start}:M{section_end}"
    ws.conditional_formatting.add(rng, CellIsRule(
        operator="greaterThan", formula=["0"],
        fill=GREEN_FILL, font=GREEN_FONT))
    ws.conditional_formatting.add(rng, CellIsRule(
        operator="lessThan", formula=["0"],
        fill=RED_FILL, font=RED_FONT))

    return row


def _build_ism_lookup(reports: list[dict]) -> dict[str, dict[int, int]]:
    """
    Build a lookup from ISM report list: {industry_name: {month_num: rank}}.

    Handles multiple months of data — each report contributes its month column.
    """
    lookup: dict[str, dict[int, int]] = {}
    for report in reports:
        month = report.get("report_month")
        rankings = report.get("rankings", {})
        if not month:
            continue
        for industry, rank in rankings.items():
            if industry not in lookup:
                lookup[industry] = {}
            lookup[industry][month] = rank
    return lookup


def _build_ism_sub_index_lookup(
    reports: list[dict], sub_index_name: str,
) -> dict[str, dict[int, int]]:
    """
    Build a lookup for a specific sub-index: {industry_name: {month_num: rank}}.

    Reads from report["sub_index_rankings"][sub_index_name].
    """
    lookup: dict[str, dict[int, int]] = {}
    for report in reports:
        month = report.get("report_month")
        sub_rankings = report.get("sub_index_rankings", {}).get(sub_index_name, {})
        if not month or not sub_rankings:
            continue
        for industry, rank in sub_rankings.items():
            if industry not in lookup:
                lookup[industry] = {}
            lookup[industry][month] = rank
    return lookup


# ---------------------------------------------------------------------------
# Sheet 5: EU Economic Sentiment
# ---------------------------------------------------------------------------

def _write_eu_esi(wb: Workbook, datasets: dict, analysis: dict):
    ws = wb.create_sheet("EU Economic Sentiment")
    ws.sheet_properties.tabColor = "002060"

    _write_title(ws, 1, "EU Economic Sentiment Indicator (mirrors 6.1)")
    ws.cell(row=2, column=1,
            value="Baseline = 100 (long-term average). Above 100 = above trend growth.").font = DATA_FONT

    eu_data = datasets.get("eu_esi")
    if eu_data is None or eu_data.empty:
        ws.cell(row=4, column=1, value="No EU ESI data available. Check FRED API key.").font = DATA_FONT
        return

    row = 4
    # Headers
    ws.cell(row=row, column=1, value="Country / Indicator")
    ws.cell(row=row, column=2, value="Latest")
    ws.cell(row=row, column=3, value="vs 100")
    ws.cell(row=row, column=4, value="Direction")
    ws.cell(row=row, column=5, value="Signal")

    # Monthly history columns
    all_dates = eu_data.index.unique().sort_values()
    recent_dates = all_dates[-min(12, len(all_dates)):]
    for i, dt in enumerate(recent_dates):
        ws.cell(row=row, column=6 + i, value=dt.strftime("%b %Y") if hasattr(dt, "strftime") else str(dt))

    _style_header_row(ws, row, 5 + len(recent_dates))

    eu_stance = analysis.get("regions", {}).get("EU")
    indicator_map = {}
    if eu_stance:
        indicator_map = {ind.name: ind for ind in eu_stance.indicators}

    for col_name in eu_data.columns:
        row += 1
        ws.cell(row=row, column=1, value=col_name).font = Font(name="Calibri", bold=True, size=10)
        ws.cell(row=row, column=1).border = THIN_BORDER

        series = eu_data[col_name].dropna()
        if not series.empty:
            latest = float(series.iloc[-1])
            ws.cell(row=row, column=2, value=round(latest, 2))
            vs100 = latest - 100
            ws.cell(row=row, column=3, value=round(vs100, 2))

            # Color the vs100 cell
            cell = ws.cell(row=row, column=3)
            if vs100 > 0:
                cell.fill = GREEN_FILL
                cell.font = GREEN_FONT
            else:
                cell.fill = RED_FILL
                cell.font = RED_FONT

        ind = indicator_map.get(col_name)
        if ind:
            ws.cell(row=row, column=4, value=ind.direction)
            cell = ws.cell(row=row, column=5, value=ind.signal.upper())
            fill, font = _signal_fill(ind.signal)
            cell.fill = fill
            cell.font = font

        for c in range(2, 6):
            _style_data_cell(ws, row, c)

        # Monthly data
        for i, dt in enumerate(recent_dates):
            val = series.get(dt) if not series.empty else None
            if val is not None and pd.notna(val):
                ws.cell(row=row, column=6 + i, value=round(float(val), 2))
            _style_data_cell(ws, row, 6 + i)

    # Conditional formatting: >100 green, <100 red on monthly data
    data_start_row = 5
    data_end_row = row
    if len(recent_dates) > 0:
        rng = f"{get_column_letter(6)}{data_start_row}:{get_column_letter(5 + len(recent_dates))}{data_end_row}"
        ws.conditional_formatting.add(rng, CellIsRule(
            operator="greaterThanOrEqual", formula=["100"],
            fill=GREEN_FILL, font=GREEN_FONT))
        ws.conditional_formatting.add(rng, CellIsRule(
            operator="lessThan", formula=["100"],
            fill=RED_FILL, font=RED_FONT))

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 6: China & UK
# ---------------------------------------------------------------------------

def _write_china_uk(wb: Workbook, datasets: dict, analysis: dict):
    ws = wb.create_sheet("China & UK")
    ws.sheet_properties.tabColor = "C00000"

    _write_title(ws, 1, "China & UK Indicators")

    row = 3
    for region, ds_key in [("China", "china"), ("UK", "uk")]:
        ws.cell(row=row, column=1, value=region).font = SUBTITLE_FONT
        rs = analysis.get("regions", {}).get(region)
        if rs:
            cell = ws.cell(row=row, column=2, value=f"Stance: {rs.stance}")
            fill, font = _stance_fill(rs.stance)
            cell.fill = fill
            cell.font = font
            cell.border = THIN_BORDER

        row += 1
        headers = ["Indicator", "Latest", "Previous", "Direction", "Date"]
        for c, h in enumerate(headers, 1):
            ws.cell(row=row, column=c, value=h)
        _style_header_row(ws, row, len(headers))

        data = datasets.get(ds_key)
        if data is not None and not data.empty:
            for col_name in data.columns:
                series = data[col_name].dropna()
                if series.empty:
                    continue
                row += 1
                ws.cell(row=row, column=1, value=col_name).font = Font(name="Calibri", bold=True, size=10)
                ws.cell(row=row, column=1).border = THIN_BORDER
                ws.cell(row=row, column=2, value=round(float(series.iloc[-1]), 2))
                if len(series) >= 2:
                    ws.cell(row=row, column=3, value=round(float(series.iloc[-2]), 2))
                ws.cell(row=row, column=4, value="rising" if len(series) >= 2 and series.iloc[-1] > series.iloc[-2] else "falling")
                ws.cell(row=row, column=5, value=str(series.index[-1].date()) if hasattr(series.index[-1], "date") else "")
                for c in range(1, 6):
                    _style_data_cell(ws, row, c)
        else:
            row += 1
            ws.cell(row=row, column=1, value="No data available").font = DATA_FONT

        row += 2

    # China note
    ws.cell(row=row, column=1, value="China Note:").font = SUBTITLE_FONT
    row += 1
    ws.cell(row=row, column=1,
            value="Use ONLY Caixin/HSBC PMI (not official govt PMI). China Caixin PMI is not freely available via API - enter manually from tradingeconomics.com/china/manufacturing-pmi").font = DATA_FONT
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Sheet 7: Historical Trends
# ---------------------------------------------------------------------------

def _write_historical_trends(wb: Workbook, datasets: dict):
    ws = wb.create_sheet("Historical Trends")
    ws.sheet_properties.tabColor = "7030A0"

    _write_title(ws, 1, "Historical Trends - All Indicators Combined")
    ws.cell(row=2, column=1, value="Use this sheet for charting. All values aligned to monthly dates.").font = DATA_FONT

    # Combine all datasets into one time-aligned DataFrame
    all_frames = []
    for key, df in datasets.items():
        if df is not None and not df.empty:
            all_frames.append(df)

    if not all_frames:
        ws.cell(row=4, column=1, value="No data available").font = DATA_FONT
        return

    combined = pd.concat(all_frames, axis=1)
    combined = combined.sort_index()

    # Resample to month-end to align different frequencies
    combined = combined.resample("ME").last()

    # Write headers
    row = 4
    ws.cell(row=row, column=1, value="Date")
    for c, col_name in enumerate(combined.columns, 2):
        ws.cell(row=row, column=c, value=col_name)
    _style_header_row(ws, row, 1 + len(combined.columns))

    # Write data
    for idx, data_row in combined.iterrows():
        row += 1
        ws.cell(row=row, column=1, value=idx.strftime("%Y-%m") if hasattr(idx, "strftime") else str(idx))
        ws.cell(row=row, column=1).font = DATA_FONT
        ws.cell(row=row, column=1).border = THIN_BORDER
        for c, val in enumerate(data_row, 2):
            if pd.notna(val):
                ws.cell(row=row, column=c, value=round(float(val), 2))
            _style_data_cell(ws, row, c)

    _auto_width(ws, min_width=10)


# ---------------------------------------------------------------------------
# Sheet 8: ISM Instructions
# ---------------------------------------------------------------------------

def _write_ism_instructions(wb: Workbook):
    ws = wb.create_sheet("ISM Instructions")
    ws.sheet_properties.tabColor = "FF6600"

    _write_title(ws, 1, "ISM Industry Rankings - Instructions")

    instructions = [
        "",
        "STEP 1: Download the ISM Report",
        "  - Go to https://www.ismworld.org/supply-management-news-and-reports/reports/ism-pmi-reports",
        "  - Download the latest Manufacturing Report on Business (ROB) PDF",
        "  - Also download the Services Report on Business",
        "",
        "STEP 2: Extract Industry Rankings Using Claude",
        "  - Open Claude chat (https://claude.ai)",
        "  - Upload the ISM Manufacturing PDF",
        "  - Use this prompt:",
        "",
        '  "From this ISM Manufacturing Report, please extract:',
        "   1. The headline PMI number",
        "   2. All sub-index values (New Orders, Production, Employment, Supplier Deliveries, Inventories)",
        "   3. The list of industries reporting GROWTH (in order from the report)",
        "   4. The list of industries reporting CONTRACTION (in order)",
        "   5. Any industries reporting NO CHANGE",
        "",
        "   Please format as a table with columns: Industry | Status (Growth/Contraction/No Change) | Rank",
        '   Assign ranks: +18 (most growth) to +1 (least growth), 0 (no change), -1 to -18 (contraction)"',
        "",
        "STEP 3: Enter Rankings in the 'US Industry Rankings' sheet",
        "  - Copy the ranked industries into the appropriate month column",
        "  - Growth industries get positive numbers (+1 to +18)",
        "  - No change industries get 0",
        "  - Contraction industries get negative numbers (-1 to -18)",
        "",
        "STEP 4: Repeat for Services Report",
        "  - Same process with the Services PDF",
        "  - Enter into the Services section of the 'US Industry Rankings' sheet",
        "",
        "TIPS:",
        "  - Do this on the 1st business day of each month when ISM reports are released",
        "  - ISM Manufacturing is released on the 1st business day",
        "  - ISM Services is released on the 3rd business day",
        "  - Look at the paragraph ABOVE 'What Respondents are Saying' for the ranking info",
        "  - Track 3+ months to spot persistent trends in industry leadership",
    ]

    for i, line in enumerate(instructions, 2):
        ws.cell(row=i, column=1, value=line).font = DATA_FONT
        if line and not line.startswith(" "):
            ws.cell(row=i, column=1).font = Font(name="Calibri", bold=True, size=10)
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=8)

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Master writer
# ---------------------------------------------------------------------------

def _write_halal_screening(wb: Workbook, halal_results: list[dict]):
    """Write the halal screening results sheet (only HALAL stocks)."""
    ws = wb.create_sheet("Halal Screening")
    ws.sheet_properties.tabColor = "00B050"  # Islamic green

    _write_title(ws, 1, "S&P 500 Halal Compliance Screening (AAOIFI Standard)")
    ws.cell(row=2, column=1,
            value="Thresholds: Debt < 30%, Liquid Assets < 30%, Haram Income < 5%"
            ).font = DATA_FONT

    # Summary stats
    total = len(halal_results)
    halal_count = sum(1 for r in halal_results if r["verdict"] == "HALAL")
    not_halal_count = sum(1 for r in halal_results if r["verdict"] == "NOT HALAL")
    doubtful_count = total - halal_count - not_halal_count

    row = 3
    ws.cell(row=row, column=1, value=f"Total Screened: {total}").font = SUBTITLE_FONT

    cell = ws.cell(row=row, column=2, value=f"HALAL: {halal_count}")
    cell.fill = GREEN_FILL
    cell.font = GREEN_FONT
    cell.border = THIN_BORDER

    cell = ws.cell(row=row, column=3, value=f"NOT HALAL: {not_halal_count}")
    cell.fill = RED_FILL
    cell.font = RED_FONT
    cell.border = THIN_BORDER

    cell = ws.cell(row=row, column=4, value=f"DOUBTFUL: {doubtful_count}")
    cell.fill = AMBER_FILL
    cell.font = AMBER_FONT
    cell.border = THIN_BORDER

    # Headers
    row = 5
    headers = [
        "Ticker", "Company", "Sector", "Industry", "Market Cap",
        "Verdict", "Debt Ratio %", "Liquid Ratio %", "Haram Income %",
        "Purification %",
    ]
    for c, h in enumerate(headers, 1):
        ws.cell(row=row, column=c, value=h)
    _style_header_row(ws, row, len(headers))

    # Sort: HALAL first (by market cap desc), then DOUBTFUL, then NOT HALAL
    verdict_order = {"HALAL": 0, "DOUBTFUL": 1, "INSUFFICIENT DATA": 2, "NOT HALAL": 3}
    sorted_results = sorted(halal_results, key=lambda r: (
        verdict_order.get(r["verdict"], 9),
        -(r.get("market_cap") or 0),
    ))

    def _fmt_mcap(mcap):
        if mcap is None:
            return "N/A"
        if mcap >= 1e12:
            return f"${mcap / 1e12:.1f}T"
        if mcap >= 1e9:
            return f"${mcap / 1e9:.1f}B"
        if mcap >= 1e6:
            return f"${mcap / 1e6:.0f}M"
        return f"${mcap:,.0f}"

    data_start_row = row + 1
    for result in sorted_results:
        row += 1
        vals = [
            result["ticker"],
            result.get("name", ""),
            result.get("sector", ""),
            result.get("industry", ""),
            _fmt_mcap(result.get("market_cap")),
            result["verdict"],
        ]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=row, column=c, value=v)
            cell.font = Font(name="Calibri", bold=True, size=10) if c == 1 else DATA_FONT
            cell.border = THIN_BORDER
            if c >= 5:
                cell.alignment = CENTER

        # Verdict colour
        verdict = result["verdict"]
        fill, font = _stance_fill(
            "BULLISH" if verdict == "HALAL" else
            "BEARISH" if verdict == "NOT HALAL" else "NEUTRAL"
        )
        cell = ws.cell(row=row, column=6)
        cell.fill = fill
        cell.font = font

        # Ratio columns (7-9): write as percentage numbers
        for col_idx, key in [(7, "debt_ratio"), (8, "liquid_ratio"), (9, "haram_income_ratio")]:
            val = result.get(key)
            if val is not None:
                ws.cell(row=row, column=col_idx, value=round(val * 100, 2))
            _style_data_cell(ws, row, col_idx)

        # Purification ratio (10)
        purif = result.get("purification_ratio")
        if purif is not None:
            ws.cell(row=row, column=10, value=round(purif * 100, 2))
        _style_data_cell(ws, row, 10)

    # Conditional formatting on ratio columns
    data_end_row = row
    if data_end_row >= data_start_row:
        # Debt and Liquid: >= 30 = red, < 30 = green
        for col_idx in [7, 8]:
            col_letter = get_column_letter(col_idx)
            rng = f"{col_letter}{data_start_row}:{col_letter}{data_end_row}"
            ws.conditional_formatting.add(rng, CellIsRule(
                operator="greaterThanOrEqual", formula=["30"],
                fill=RED_FILL, font=RED_FONT))
            ws.conditional_formatting.add(rng, CellIsRule(
                operator="lessThan", formula=["30"],
                fill=GREEN_FILL, font=GREEN_FONT))

        # Haram income: >= 5 = red, < 5 = green
        col_letter = get_column_letter(9)
        rng = f"{col_letter}{data_start_row}:{col_letter}{data_end_row}"
        ws.conditional_formatting.add(rng, CellIsRule(
            operator="greaterThanOrEqual", formula=["5"],
            fill=RED_FILL, font=RED_FONT))
        ws.conditional_formatting.add(rng, CellIsRule(
            operator="lessThan", formula=["5"],
            fill=GREEN_FILL, font=GREEN_FONT))

    _auto_width(ws)


def write_workbook(datasets: dict, analysis: dict, ism_data: dict | None = None,
                   halal_results: list[dict] | None = None) -> str:
    """
    Generate the full Excel workbook.

    Args:
        datasets: Dict of DataFrames from data fetchers.
        analysis: Dict from analysis module.
        ism_data: Optional dict with keys "manufacturing" and/or "services",
                  each containing a list of ISM report dicts.
        halal_results: Optional list of halal screening result dicts.

    Returns the path to the output file.
    """
    logger.info("Writing Excel workbook...")
    wb = Workbook()

    _write_summary_dashboard(wb, analysis)
    _write_world_gdp_view(wb, datasets, analysis)
    _write_us_indicators(wb, datasets, analysis)
    _write_industry_rankings(wb, ism_data=ism_data)
    _write_eu_esi(wb, datasets, analysis)
    _write_china_uk(wb, datasets, analysis)
    _write_historical_trends(wb, datasets)
    _write_ism_instructions(wb)

    if halal_results:
        _write_halal_screening(wb, halal_results)

    output_path = str(config.EXCEL_OUTPUT)
    wb.save(output_path)
    logger.info("  Saved workbook to %s", output_path)
    return output_path
