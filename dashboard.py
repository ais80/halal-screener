"""
SABR World Economic View - HTML Dashboard Generator

Generates a standalone HTML file with Chart.js charts, traffic lights,
trend summaries, and current readings vs thresholds.
"""

import json
import logging
from datetime import datetime

import pandas as pd

import config
from analysis import RegionStance, IndicatorReading

logger = logging.getLogger(__name__)


def _color_hex(color: str) -> str:
    """Convert stance color to hex."""
    return {"green": "#28a745", "amber": "#ffc107", "red": "#dc3545"}.get(color, "#6c757d")


def _sparkline_data(series: pd.Series, n: int = 6) -> list[dict]:
    """Extract last n data points as [{x: date, y: value}] for Chart.js."""
    clean = series.dropna().tail(n)
    points = []
    for dt, val in clean.items():
        label = dt.strftime("%b %Y") if hasattr(dt, "strftime") else str(dt)
        points.append({"x": label, "y": round(float(val), 2)})
    return points


def _build_region_card(rs: RegionStance, datasets: dict, ds_key: str) -> dict:
    """Build data dict for one region card."""
    indicators = []
    for ind in rs.indicators:
        indicators.append({
            "name": ind.name,
            "value": round(ind.latest_value, 2) if ind.latest_value is not None else "N/A",
            "date": ind.latest_date or "",
            "direction": ind.direction,
            "signal": ind.signal,
            "note": ind.threshold_note,
        })

    # Sparkline data for key indicators
    sparklines = {}
    df = datasets.get(ds_key)
    if df is not None:
        for col in df.columns:
            data = _sparkline_data(df[col])
            if data:
                sparklines[col] = data

    return {
        "region": rs.region,
        "stance": rs.stance,
        "color": _color_hex(rs.color),
        "headline": rs.headline,
        "indicators": indicators,
        "sparklines": sparklines,
    }


def generate_dashboard(datasets: dict, analysis: dict,
                       halal_results: list[dict] | None = None) -> str:
    """
    Generate standalone HTML dashboard.
    Returns path to output file.
    """
    logger.info("Generating HTML dashboard...")

    # Build region cards
    cards = []
    region_ds_map = {"US": "us", "EU": "eu_esi", "UK": "uk", "China": "china"}
    for region_name in ["US", "EU", "UK", "China"]:
        rs = analysis.get("regions", {}).get(region_name)
        if rs:
            cards.append(_build_region_card(rs, datasets, region_ds_map[region_name]))

    g = analysis.get("global", {})
    global_stance = g.get("stance", "N/A")
    global_color = _color_hex(g.get("color", "amber"))
    global_headline = g.get("headline", "")

    # Build all-indicators table
    all_indicators = []
    for card in cards:
        for ind in card["indicators"]:
            all_indicators.append({**ind, "region": card["region"]})

    # Serialize sparkline data for JS
    all_sparklines = {}
    for card in cards:
        for key, data in card["sparklines"].items():
            safe_key = key.replace(" ", "_").replace("(", "").replace(")", "").replace("/", "_").replace("%", "pct")
            all_sparklines[safe_key] = {
                "label": key,
                "region": card["region"],
                "data": data,
            }

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    html = _render_html(
        cards=cards,
        global_stance=global_stance,
        global_color=global_color,
        global_headline=global_headline,
        all_indicators=all_indicators,
        all_sparklines=all_sparklines,
        timestamp=timestamp,
        halal_results=halal_results,
    )

    output_path = str(config.HTML_OUTPUT)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    logger.info("  Saved dashboard to %s", output_path)
    return output_path


def _render_html(*, cards, global_stance, global_color, global_headline,
                 all_indicators, all_sparklines, timestamp,
                 halal_results=None) -> str:
    """Render the full HTML string."""

    # Build indicator rows HTML
    indicator_rows = ""
    for ind in all_indicators:
        signal = ind["signal"]
        badge_class = {
            "bullish": "badge-green",
            "bearish": "badge-red",
            "cautious": "badge-amber",
            "neutral": "badge-grey",
        }.get(signal, "badge-grey")

        indicator_rows += f"""
        <tr>
          <td>{ind['region']}</td>
          <td>{ind['name']}</td>
          <td><strong>{ind['value']}</strong></td>
          <td>{ind['direction']}</td>
          <td><span class="badge {badge_class}">{signal.upper()}</span></td>
          <td>{ind['note']}</td>
          <td>{ind['date']}</td>
        </tr>"""

    # Build region cards HTML
    region_cards_html = ""
    for card in cards:
        ind_list = ""
        for ind in card["indicators"][:6]:
            arrow = {"rising": "&#9650;", "falling": "&#9660;", "flat": "&#9654;"}.get(ind["direction"], "")
            arrow_class = {"rising": "arrow-up", "falling": "arrow-down"}.get(ind["direction"], "arrow-flat")
            ind_list += f"""
            <div class="indicator-row">
              <span class="ind-name">{ind['name']}</span>
              <span class="ind-value">{ind['value']}</span>
              <span class="{arrow_class}">{arrow}</span>
            </div>"""

        region_cards_html += f"""
        <div class="region-card">
          <div class="region-header">
            <span class="traffic-light" style="background:{card['color']}"></span>
            <h3>{card['region']}</h3>
            <span class="stance-badge" style="background:{card['color']}">{card['stance']}</span>
          </div>
          <p class="headline">{card['headline']}</p>
          <div class="indicators">{ind_list}</div>
        </div>"""

    # Build sparkline chart configs
    sparkline_canvases = ""
    sparkline_scripts = ""
    for i, (key, sp) in enumerate(all_sparklines.items()):
        canvas_id = f"spark_{i}"
        sparkline_canvases += f"""
        <div class="sparkline-box">
          <div class="spark-label">{sp['region']} - {sp['label']}</div>
          <canvas id="{canvas_id}" height="60"></canvas>
        </div>"""

        labels = json.dumps([p["x"] for p in sp["data"]])
        values = json.dumps([p["y"] for p in sp["data"]])
        sparkline_scripts += f"""
        new Chart(document.getElementById('{canvas_id}'), {{
          type: 'line',
          data: {{
            labels: {labels},
            datasets: [{{
              data: {values},
              borderColor: '{_color_hex(cards[0]["color"] if cards else "amber")}',
              borderWidth: 2,
              fill: false,
              pointRadius: 2,
              tension: 0.3,
            }}]
          }},
          options: {{
            responsive: true,
            maintainAspectRatio: false,
            plugins: {{ legend: {{ display: false }} }},
            scales: {{
              x: {{ display: false }},
              y: {{ display: true, ticks: {{ font: {{ size: 9 }} }} }}
            }}
          }}
        }});"""

    # Build halal section HTML
    halal_section_html = ""
    if halal_results:
        total = len(halal_results)
        h_halal = [r for r in halal_results if r["verdict"] == "HALAL"]
        h_not = sum(1 for r in halal_results if r["verdict"] == "NOT HALAL")
        h_doubt = total - len(h_halal) - h_not
        h_pct = (len(h_halal) / total * 100) if total > 0 else 0

        # Top halal stocks by market cap
        top_halal = sorted(h_halal, key=lambda r: r.get("market_cap") or 0, reverse=True)
        halal_table_rows = ""
        for r in top_halal[:20]:
            purif = f"{r['purification_ratio'] * 100:.2f}%" if r.get("purification_ratio") is not None else "N/A"
            mcap = r.get("market_cap")
            if mcap and mcap >= 1e12:
                mcap_str = f"${mcap / 1e12:.1f}T"
            elif mcap and mcap >= 1e9:
                mcap_str = f"${mcap / 1e9:.1f}B"
            elif mcap and mcap >= 1e6:
                mcap_str = f"${mcap / 1e6:.0f}M"
            else:
                mcap_str = "N/A"
            halal_table_rows += f"""
            <tr>
              <td><strong>{r['ticker']}</strong></td>
              <td>{r.get('name', '')}</td>
              <td>{r.get('sector', '')}</td>
              <td>{mcap_str}</td>
              <td><span class="badge badge-green">HALAL</span></td>
              <td>{purif}</td>
            </tr>"""

        halal_section_html = f"""
        <h2>Top Halal Stocks (S&amp;P 500 AAOIFI Screening)</h2>
        <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-bottom:20px;">
          <div style="background:#fff; border-radius:8px; padding:16px; text-align:center; box-shadow:0 1px 4px rgba(0,0,0,0.06);">
            <div style="font-size:28px; font-weight:800;">{total}</div>
            <div style="font-size:12px; color:#636e72;">Stocks Screened</div>
          </div>
          <div style="background:#C6EFCE; border-radius:8px; padding:16px; text-align:center;">
            <div style="font-size:28px; font-weight:800; color:#006100;">{len(h_halal)}</div>
            <div style="font-size:12px; color:#006100;">Halal ({h_pct:.0f}%)</div>
          </div>
          <div style="background:#FFC7CE; border-radius:8px; padding:16px; text-align:center;">
            <div style="font-size:28px; font-weight:800; color:#9C0006;">{h_not}</div>
            <div style="font-size:12px; color:#9C0006;">Not Halal</div>
          </div>
          <div style="background:#FFEB9C; border-radius:8px; padding:16px; text-align:center;">
            <div style="font-size:28px; font-weight:800; color:#9C6500;">{h_doubt}</div>
            <div style="font-size:12px; color:#9C6500;">Doubtful</div>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ticker</th><th>Company</th><th>Sector</th>
                <th>Market Cap</th><th>Verdict</th><th>Purification %</th>
              </tr>
            </thead>
            <tbody>
              {halal_table_rows}
            </tbody>
          </table>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SABR World Economic View</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #f5f6fa; color: #2d3436; }}
  .container {{ max-width: 1400px; margin: 0 auto; padding: 20px; }}

  /* Global banner */
  .global-banner {{
    background: {global_color}; color: #fff; text-align: center;
    padding: 24px; border-radius: 12px; margin-bottom: 24px;
    box-shadow: 0 4px 12px rgba(0,0,0,0.15);
  }}
  .global-banner h1 {{ font-size: 28px; margin-bottom: 4px; }}
  .global-banner .stance {{ font-size: 42px; font-weight: 800; letter-spacing: 2px; }}
  .global-banner .subtitle {{ font-size: 14px; opacity: 0.9; }}

  /* Region cards */
  .region-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; margin-bottom: 30px; }}
  .region-card {{
    background: #fff; border-radius: 10px; padding: 20px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08); border-top: 4px solid #ddd;
  }}
  .region-header {{ display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }}
  .region-header h3 {{ flex: 1; font-size: 20px; }}
  .traffic-light {{
    width: 18px; height: 18px; border-radius: 50%; display: inline-block;
    box-shadow: 0 0 6px rgba(0,0,0,0.3);
  }}
  .stance-badge {{
    color: #fff; font-size: 11px; font-weight: 700; padding: 3px 10px;
    border-radius: 12px; text-transform: uppercase;
  }}
  .headline {{ font-size: 13px; color: #636e72; margin-bottom: 12px; }}
  .indicator-row {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 5px 0; border-bottom: 1px solid #f0f0f0; font-size: 13px;
  }}
  .ind-name {{ flex: 1; }}
  .ind-value {{ font-weight: 600; margin-right: 8px; }}
  .arrow-up {{ color: #28a745; }}
  .arrow-down {{ color: #dc3545; }}
  .arrow-flat {{ color: #6c757d; }}

  /* Sparklines */
  h2 {{ margin: 30px 0 16px; font-size: 22px; color: #1F4E79; }}
  .sparkline-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; margin-bottom: 30px; }}
  .sparkline-box {{ background: #fff; border-radius: 8px; padding: 12px; box-shadow: 0 1px 4px rgba(0,0,0,0.06); }}
  .spark-label {{ font-size: 12px; font-weight: 600; color: #636e72; margin-bottom: 6px; }}

  /* All indicators table */
  .table-wrap {{ overflow-x: auto; margin-bottom: 30px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 4px rgba(0,0,0,0.06); }}
  th {{ background: #1F4E79; color: #fff; padding: 10px 12px; text-align: left; font-size: 13px; }}
  td {{ padding: 8px 12px; border-bottom: 1px solid #f0f0f0; font-size: 13px; }}
  tr:hover {{ background: #f8f9ff; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight: 700; color: #fff; }}
  .badge-green {{ background: #28a745; }}
  .badge-red {{ background: #dc3545; }}
  .badge-amber {{ background: #ffc107; color: #333; }}
  .badge-grey {{ background: #6c757d; }}

  /* Footer */
  .footer {{ text-align: center; font-size: 12px; color: #b2bec3; padding: 20px 0; }}
</style>
</head>
<body>
<div class="container">

  <!-- Global stance banner -->
  <div class="global-banner">
    <h1>SABR World Economic View</h1>
    <div class="stance">{global_stance}</div>
    <div class="subtitle">{global_headline}</div>
  </div>

  <!-- Region cards -->
  <div class="region-grid">
    {region_cards_html}
  </div>

  <!-- Sparkline trends -->
  <h2>6-Month Trends</h2>
  <div class="sparkline-grid">
    {sparkline_canvases}
  </div>

  <!-- Halal screening section -->
  {halal_section_html}

  <!-- All indicators table -->
  <h2>All Current Readings</h2>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>Region</th><th>Indicator</th><th>Value</th>
          <th>Direction</th><th>Signal</th><th>Threshold Note</th><th>Date</th>
        </tr>
      </thead>
      <tbody>
        {indicator_rows}
      </tbody>
    </table>
  </div>

  <div class="footer">
    SABR / WISS World Economic View | Last updated: {timestamp} | Data: FRED, Yahoo Finance, European Commission
  </div>

</div>

<script>
{sparkline_scripts}
</script>
</body>
</html>"""
