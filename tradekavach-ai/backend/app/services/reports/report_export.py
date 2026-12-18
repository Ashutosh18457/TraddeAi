import csv
import io
from datetime import datetime
from typing import Any, Dict
from xml.sax.saxutils import escape as xml_escape

from openpyxl import Workbook
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _sanitize_cell(val: Any) -> str:
    s = str(val if val is not None else "")
    if s.startswith(("=", "+", "-", "@")):
        return "'" + s
    return s


def export_report_pdf(payload: Dict[str, Any], user_name: str) -> bytes:
    """Build a multi-section institutional TradeReport AI PDF using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = []

    perf = payload.get("performance", {})
    chg = payload.get("charges", {})
    beh = payload.get("behaviour", {})
    risk = payload.get("risk", {})
    opt = payload.get("options", {})
    sc = payload.get("scorecard", {})
    ins = payload.get("ai_insights", {})

    badge = "DEMO DATASET" if payload.get("is_demo_data") else "VERIFIED USER UPLOADS"
    safe_user = xml_escape(str(user_name or ""))
    safe_rtype = xml_escape(str(payload.get("report_type", "")))
    safe_start = xml_escape(str(payload.get("period_start", "")))
    safe_end = xml_escape(str(payload.get("period_end", "")))
    elements.append(Paragraph("TradeKavach AI — TradeReport AI", styles["Title"]))
    elements.append(
        Paragraph(
            f"<b>Report Type:</b> {safe_rtype} | <b>Period:</b> {safe_start} to {safe_end} | "
            f"<b>Account:</b> {safe_user} | <b>Source:</b> {badge}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 8))
    elements.append(
        Paragraph(
            "<i>Disclaimer: Deterministic historical analytics and educational insights only. "
            "No buy/sell recommendations or profit guarantees. Unrealized P&L is omitted when live market prices are unavailable.</i>",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 12))

    # Financial Summary Table
    elements.append(Paragraph("1. Financial Summary", styles["Heading2"]))
    fin_rows = [
        ["Metric", "Value"],
        ["Closed Trades", str(perf.get("total_trades", 0))],
        ["Win Rate", f"{perf.get('win_rate', 0)}%"],
        ["Gross P&L", f"INR {perf.get('gross_pnl', 0):,.2f}"],
        ["Total Charges", f"INR {chg.get('total_charges', 0):,.2f}"],
        ["Realized Net P&L", f"INR {perf.get('net_pnl', 0):,.2f}"],
        ["Unrealized P&L", "Unavailable (no live market feed)" if perf.get("unrealized_pnl") is None else f"INR {perf['unrealized_pnl']:,.2f}"],
    ]
    t1 = Table(fin_rows, colWidths=[230, 250])
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(t1)
    elements.append(Spacer(1, 12))

    # Daily P&L Bar Chart (when daily points exist)
    daily = perf.get("daily_breakdown", [])[:14]
    if daily:
        elements.append(Paragraph("2. Daily Net P&L Chart", styles["Heading2"]))
        drawing = Drawing(460, 140)
        chart = VerticalBarChart()
        chart.x = 40
        chart.y = 20
        chart.height = 100
        chart.width = 400
        chart.data = [[d["net_pnl"] for d in daily]]
        chart.categoryAxis.categoryNames = [d["date"][-5:] for d in daily]
        chart.bars[0].fillColor = colors.HexColor("#10b981")
        drawing.add(chart)
        elements.append(drawing)
        elements.append(Spacer(1, 10))

    # Charges Breakdown
    elements.append(Paragraph("3. Charges Breakdown", styles["Heading2"]))
    chg_rows = [["Component", "Amount (INR)"]] + [
        [k, f"INR {v:,.2f}"] for k, v in chg.get("itemized", {}).items()
    ]
    if len(chg_rows) == 1:
        chg_rows.append(["No charges recorded", "INR 0.00"])
    t2 = Table(chg_rows, colWidths=[230, 250])
    t2.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(t2)
    elements.append(Spacer(1, 12))

    # Behaviour, Risk, Options & Scorecard Summaries
    elements.append(Paragraph("4. Behaviour, Risk & Options Summary", styles["Heading2"]))
    elements.append(
        Paragraph(
            f"<b>TradingMirror AI:</b> Overtrading Days: {beh.get('overtrading_days', 0)} | "
            f"Revenge Pattern Events: {beh.get('revenge_events_count', 0)} | "
            f"Discipline Score: {beh.get('discipline_score') if beh.get('discipline_score') is not None else 'Insufficient data'}",
            styles["Normal"],
        )
    )
    elements.append(
        Paragraph(
            f"<b>RiskKavach:</b> Status: {risk.get('overall_status', 'SAFE')} | "
            f"Daily Loss Violations: {risk.get('daily_loss_violations', 0)} | "
            f"Open Alerts: {risk.get('open_alerts_count', 0)} | Cooldowns: {risk.get('cooldown_sessions_count', 0)}",
            styles["Normal"],
        )
    )
    elements.append(
        Paragraph(
            f"<b>OptionLens:</b> Options Trades: {opt.get('options_trades_count', 0)} | "
            f"Options Net P&L: {opt.get('options_net_pnl') if opt.get('options_net_pnl') is not None else 'Unavailable'} | "
            f"Strategies Simulated: {len(opt.get('strategies_simulated', []))}",
            styles["Normal"],
        )
    )
    elements.append(
        Paragraph(
            f"<b>Performance Scorecard:</b> {sc.get('overall_score') if sc.get('overall_score') is not None else 'Insufficient data'} "
            f"(Confidence: {sc.get('confidence', 'INSUFFICIENT')})",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 12))

    # AI Insights
    elements.append(
        Paragraph(
            f"5. Evidence-Backed Insights ({ins.get('provider', 'DETERMINISTIC_ENGINE')})",
            styles["Heading2"],
        )
    )
    for item in ins.get("insights", []):
        safe_hl = xml_escape(str(item.get("headline", "")))
        safe_nar = xml_escape(str(item.get("narrative", "")))
        elements.append(Paragraph(f"• <b>{safe_hl}:</b> {safe_nar}", styles["Normal"]))
        elements.append(Spacer(1, 4))

    elements.append(Spacer(1, 10))
    elements.append(
        Paragraph(
            f"<i>Calculation Version: {payload.get('calculation_version', 'TRADEREPORT_V1')} | "
            f"Generated UTC: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} | {sc.get('methodology', '')}</i>",
            styles["Normal"],
        )
    )

    doc.build(elements)
    return buffer.getvalue()


def export_report_csv(payload: Dict[str, Any]) -> bytes:
    """Export report summary, daily breakdown, charges, and insights as sanitized CSV."""
    output = io.StringIO()
    writer = csv.writer(output)

    perf = payload.get("performance", {})
    chg = payload.get("charges", {})
    sc = payload.get("scorecard", {})

    writer.writerow(["Section", "Metric", "Value"])
    writer.writerow(["Meta", "Report Type", _sanitize_cell(payload.get("report_type"))])
    writer.writerow(["Meta", "Period Start", _sanitize_cell(payload.get("period_start"))])
    writer.writerow(["Meta", "Period End", _sanitize_cell(payload.get("period_end"))])
    writer.writerow(["Meta", "Is Demo Data", _sanitize_cell(payload.get("is_demo_data"))])
    writer.writerow(["PnL", "Total Trades", perf.get("total_trades", 0)])
    writer.writerow(["PnL", "Gross PnL", perf.get("gross_pnl", 0)])
    writer.writerow(["Charges", "Total Charges", chg.get("total_charges", 0)])
    writer.writerow(["PnL", "Net PnL", perf.get("net_pnl", 0)])
    writer.writerow(["PnL", "Win Rate %", perf.get("win_rate", 0)])
    writer.writerow(["Scorecard", "Overall Score", _sanitize_cell(sc.get("overall_score", "INSUFFICIENT"))])

    writer.writerow([])
    writer.writerow(["Daily Date", "Trades", "Win Rate %", "Gross PnL", "Charges", "Net PnL"])
    for d in perf.get("daily_breakdown", []):
        writer.writerow([d["date"], d["trades"], d["win_rate"], d["gross_pnl"], d["charges"], d["net_pnl"]])

    writer.writerow([])
    writer.writerow(["Insight Category", "Headline", "Narrative"])
    for item in payload.get("ai_insights", {}).get("insights", []):
        writer.writerow([_sanitize_cell(item["category"]), _sanitize_cell(item["headline"]), _sanitize_cell(item["narrative"])])

    return output.getvalue().encode("utf-8")


def export_report_xlsx(payload: Dict[str, Any]) -> bytes:
    """Export multi-sheet Excel (.xlsx) workbook using openpyxl."""
    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Summary"

    perf = payload.get("performance", {})
    chg = payload.get("charges", {})
    sc = payload.get("scorecard", {})

    ws_sum.append(["Metric", "Value"])
    for row in [
        ("Report Type", payload.get("report_type")),
        ("Period Start", payload.get("period_start")),
        ("Period End", payload.get("period_end")),
        ("Total Trades", perf.get("total_trades", 0)),
        ("Gross PnL", perf.get("gross_pnl", 0)),
        ("Total Charges", chg.get("total_charges", 0)),
        ("Net PnL", perf.get("net_pnl", 0)),
        ("Win Rate %", perf.get("win_rate", 0)),
        ("Scorecard", sc.get("overall_score") if sc.get("overall_score") is not None else "INSUFFICIENT"),
    ]:
        ws_sum.append(list(row))

    ws_daily = wb.create_sheet("DailyBreakdown")
    ws_daily.append(["Date", "Trades", "Win Rate %", "Gross PnL", "Charges", "Net PnL"])
    for d in perf.get("daily_breakdown", []):
        ws_daily.append([d["date"], d["trades"], d["win_rate"], d["gross_pnl"], d["charges"], d["net_pnl"]])

    ws_chg = wb.create_sheet("Charges")
    ws_chg.append(["Charge Type", "Amount (INR)"])
    for k, v in chg.get("itemized", {}).items():
        ws_chg.append([k, v])

    ws_ins = wb.create_sheet("Insights")
    ws_ins.append(["Category", "Headline", "Narrative"])
    for item in payload.get("ai_insights", {}).get("insights", []):
        ws_ins.append([item["category"], item["headline"], item["narrative"]])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
