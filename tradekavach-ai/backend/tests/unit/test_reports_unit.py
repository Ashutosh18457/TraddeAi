from datetime import date, datetime
from decimal import Decimal
import pytest

from app.services.behaviour import TradeRecord
from app.services.reports.insight_engine import generate_report_insights
from app.services.reports.monthly_report import build_monthly_comparison
from app.services.reports.performance_analysis import compute_performance_analysis
from app.services.reports.report_export import export_report_csv, export_report_pdf, export_report_xlsx
from app.services.reports.report_validation import ReportValidationError, validate_report_period
from app.services.reports.scorecard import compute_performance_scorecard
from app.services.reports.weekly_report import build_weekly_comparison


def _tr(idx: int, d: date, gross: str, chg: str) -> TradeRecord:
    g = Decimal(gross)
    c = Decimal(chg)
    return TradeRecord(
        id=f"rep-t-{idx}",
        symbol="NIFTY26DEC24500CE",
        segment="FNO_OPT",
        broker_name="groww",
        quantity=Decimal("75"),
        turnover=Decimal("15000"),
        gross_pnl=g,
        total_charges=c,
        net_pnl=g - c,
        entry_time=datetime(d.year, d.month, d.day, 9, 30),
        exit_time=datetime(d.year, d.month, d.day, 10, 0),
        trade_date=d,
        holding_minutes=30,
    )


def test_period_validation():
    rt, s, e = validate_report_period("DAILY", reference_date=date(2026, 12, 18))
    assert rt == "DAILY" and s == e == date(2026, 12, 18)

    with pytest.raises(ReportValidationError):
        validate_report_period("CUSTOM", period_start=date(2026, 12, 20), period_end=date(2026, 12, 10))
    with pytest.raises(ReportValidationError):
        validate_report_period("CUSTOM", period_start=date(2025, 1, 1), period_end=date(2026, 12, 18))


def test_performance_reconciliation_and_missing_data():
    empty = compute_performance_analysis([])
    assert empty["status"] == "NO_TRADES"
    assert empty["unrealized_pnl"] is None

    d = date(2026, 12, 18)
    trades = [_tr(1, d, "1000", "80"), _tr(2, d, "-400", "80"), _tr(3, d, "600", "80")]
    perf = compute_performance_analysis(trades)
    assert perf["gross_pnl"] == 1200.0
    assert perf["total_charges"] == 240.0
    assert perf["net_pnl"] == 960.0
    assert perf["unrealized_pnl"] is None


def test_weekly_and_monthly_comparisons():
    d_curr = date(2026, 12, 18)
    d_prev = date(2026, 12, 10)
    curr_perf = compute_performance_analysis([_tr(1, d_curr, "1000", "100")])

    no_prior_w = build_weekly_comparison(curr_perf, [])
    assert no_prior_w["available"] is False

    with_prior_w = build_weekly_comparison(curr_perf, [_tr(2, d_prev, "500", "100")])
    assert with_prior_w["available"] is True
    assert with_prior_w["net_pnl_change"] == 500.0

    with_prior_m = build_monthly_comparison(curr_perf, [_tr(3, date(2026, 11, 15), "300", "100")])
    assert with_prior_m["available"] is True
    assert with_prior_m["net_pnl_change"] == 700.0


def test_scorecard_and_insights_and_exports():
    d = date(2026, 12, 18)
    small_perf = compute_performance_analysis([_tr(1, d, "500", "100")])
    sc_small = compute_performance_scorecard(small_perf, {"charges_pct_of_gross": 20}, {}, {})
    assert sc_small["overall_score"] is None
    assert sc_small["confidence"] == "INSUFFICIENT"

    trades = [_tr(i, d, "600" if i % 2 == 0 else "-200", "80") for i in range(6)]
    perf = compute_performance_analysis(trades)
    chg = {"total_charges": 480.0, "gross_pnl": 1200.0, "charges_pct_of_gross": 40.0, "itemized": {"BROKERAGE": 240.0, "STT": 240.0}}
    beh = {"sizing_variation_cv": 0.1, "discipline_score": 85, "overtrading_days": 0, "sessions": []}
    risk = {"daily_loss_violations": 0, "position_violations_count": 0, "alerts_count": 0}
    sc = compute_performance_scorecard(perf, chg, beh, risk)
    assert sc["overall_score"] is not None
    assert 0 <= sc["overall_score"] <= 100

    ins = generate_report_insights(perf, chg, beh, risk, {})
    assert ins["provider"] == "DETERMINISTIC_ENGINE"
    assert len(ins["insights"]) >= 1
    assert "evidence" in ins["insights"][0]

    payload = {
        "report_type": "DAILY",
        "period_start": "2026-12-18",
        "period_end": "2026-12-18",
        "is_demo_data": False,
        "calculation_version": "TRADEREPORT_V1",
        "performance": perf,
        "charges": chg,
        "behaviour": beh,
        "risk": risk,
        "options": {"options_trades_count": 6, "options_net_pnl": 720.0, "strategies_simulated": []},
        "scorecard": sc,
        "ai_insights": ins,
    }
    pdf = export_report_pdf(payload, "Test Trader")
    assert pdf.startswith(b"%PDF")
    csv_bytes = export_report_csv(payload)
    assert b"Gross PnL" in csv_bytes
    xlsx_bytes = export_report_xlsx(payload)
    assert xlsx_bytes.startswith(b"PK")
