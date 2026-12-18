import io
from datetime import datetime
from typing import List
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.entities import ExecutedTrade


def build_trueprofit_pdf(
    user_name: str,
    trades: List[ExecutedTrade],
    is_demo: bool,
    charges_breakdown: dict[str, float],
) -> bytes:
    """Generate a downloadable Phase 1 TrueProfit PDF report using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = []

    dataset_badge = "DEMO DATASET (SAMPLE)" if is_demo else "USER UPLOADED DATA"
    safe_user = xml_escape(str(user_name or ""))
    elements.append(Paragraph("TradeKavach AI — TrueProfit X-Ray Report", styles["Title"]))
    elements.append(
        Paragraph(
            f"Account: {safe_user} | Dataset: <b>{dataset_badge}</b> | Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 10))
    elements.append(
        Paragraph(
            "<i>Disclaimer: Educational & deterministic cost-accounting analytics only. "
            "No buy/sell recommendations or profit guarantees. Charges marked ESTIMATED_RULE use indicative NSE schedules.</i>",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 14))

    total_gross = sum(float(t.gross_pnl) for t in trades)
    total_charges = sum(float(t.total_charges) for t in trades)
    total_net = sum(float(t.net_pnl) for t in trades)
    wins = sum(1 for t in trades if float(t.net_pnl) > 0)
    win_rate = round((wins / len(trades)) * 100, 2) if trades else 0.0

    summary_data = [
        ["Metric", "Value"],
        ["Closed Round-Trip Trades", str(len(trades))],
        ["Net Win Rate", f"{win_rate}%"],
        ["Gross P&L (Before Charges)", f"INR {total_gross:,.2f}"],
        ["Total Brokerage & Statutory Charges", f"INR {total_charges:,.2f}"],
        ["True Net P&L (After Charges)", f"INR {total_net:,.2f}"],
    ]
    summary_table = Table(summary_data, colWidths=[260, 220])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("Charges Breakdown", styles["Heading2"]))
    charge_rows = [["Charge Component", "Amount (INR)"]]
    for k, v in charges_breakdown.items():
        charge_rows.append([k, f"INR {v:,.2f}"])
    charge_table = Table(charge_rows, colWidths=[260, 220])
    charge_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(charge_table)
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("Recent Executed Trades (Max 25 Rows)", styles["Heading2"]))
    trade_rows = [["Symbol", "Segment", "Qty", "Gross", "Charges", "Net P&L", "Source"]]
    for t in trades[:25]:
        trade_rows.append(
            [
                t.symbol[:18],
                t.segment,
                f"{float(t.quantity):g}",
                f"{float(t.gross_pnl):,.2f}",
                f"{float(t.total_charges):,.2f}",
                f"{float(t.net_pnl):,.2f}",
                t.charge_source,
            ]
        )

    t_table = Table(trade_rows, colWidths=[105, 70, 40, 65, 65, 70, 75])
    t_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#064e3b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(t_table)

    doc.build(elements)
    return buffer.getvalue()
