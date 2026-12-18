import json
from collections import defaultdict
from datetime import date, datetime, time
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import (
    Charge,
    CooldownSession,
    ExecutedTrade,
    GeneratedReport,
    PerformanceScoreHistory,
    Report,
    ReportExportHistory,
    ReportInsight,
    ReportSchedule,
    RiskAlert,
    RiskRule,
    TradingJournal,
    User,
)
from app.schemas.reports import (
    CustomReportRequest,
    GeneratedReportSummary,
    ReportGenerateRequest,
    ReportListResponse,
    ReportScheduleUpdateRequest,
)
from app.services.audit import record_audit_event
from app.services.behaviour import TradeRecord
from app.services.pdf_report import build_trueprofit_pdf
from app.services.reports.behaviour_summary import compute_behaviour_summary
from app.services.reports.charges_analysis import compute_charges_analysis
from app.services.reports.performance_analysis import compute_performance_analysis
from app.services.reports.report_builder import build_and_persist_report
from app.services.reports.report_export import export_report_csv, export_report_pdf, export_report_xlsx
from app.services.reports.report_validation import ReportValidationError, validate_timezone
from app.services.reports.risk_summary import compute_risk_summary
from app.services.reports.scorecard import compute_performance_scorecard
from app.services.risk import RiskRuleConfig

router = APIRouter(prefix="/reports", tags=["TradeReport AI"])


def _load_period_trades(
    db: Session,
    user_id: str,
    is_demo: bool,
    date_from: Optional[date],
    date_to: Optional[date],
) -> tuple[list[ExecutedTrade], list[TradeRecord]]:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="date_from must be <= date_to.")

    q = db.query(ExecutedTrade).filter(
        ExecutedTrade.user_id == user_id,
        ExecutedTrade.is_demo_data == is_demo,
    )
    if date_from:
        q = q.filter(ExecutedTrade.exit_time >= datetime.combine(date_from, time.min))
    if date_to:
        q = q.filter(ExecutedTrade.exit_time <= datetime.combine(date_to, time.max))

    rows = q.order_by(ExecutedTrade.exit_time.asc()).limit(5000).all()
    records = [
        TradeRecord(
            id=r.id,
            symbol=r.symbol,
            segment=r.segment,
            broker_name=r.broker_name,
            quantity=Decimal(r.quantity),
            turnover=Decimal(r.turnover),
            gross_pnl=Decimal(r.gross_pnl),
            total_charges=Decimal(r.total_charges),
            net_pnl=Decimal(r.net_pnl),
            entry_time=r.entry_time,
            exit_time=r.exit_time,
            trade_date=r.trade_date,
            holding_minutes=r.holding_minutes,
        )
        for r in rows
    ]
    return rows, records


# --- Phase 1 preserved endpoints ---

@router.get("/trueprofit/pdf")
def download_trueprofit_pdf(
    is_demo: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate and download a Phase 1 TrueProfit PDF report for user's real or demo trades."""
    trades = (
        db.query(ExecutedTrade)
        .filter(ExecutedTrade.user_id == current_user.id, ExecutedTrade.is_demo_data == is_demo)
        .order_by(ExecutedTrade.exit_time.desc())
        .all()
    )
    if not trades:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No trades available to generate a PDF report.",
        )

    trade_ids = [t.id for t in trades]
    charges_breakdown: dict[str, float] = defaultdict(float)
    for c in db.query(Charge).filter(Charge.executed_trade_id.in_(trade_ids)).all():
        charges_breakdown[c.charge_type] += float(c.amount)
    charges_breakdown = {k: round(v, 2) for k, v in charges_breakdown.items()}

    pdf_bytes = build_trueprofit_pdf(
        user_name=current_user.full_name,
        trades=trades,
        is_demo=is_demo,
        charges_breakdown=charges_breakdown,
    )

    dates = [t.trade_date for t in trades]
    db.add(
        Report(
            user_id=current_user.id,
            report_type="TRUEPROFIT_PDF",
            period_start=min(dates),
            period_end=max(dates),
            summary_json=json.dumps(
                {
                    "trades": len(trades),
                    "gross_pnl": round(sum(float(t.gross_pnl) for t in trades), 2),
                    "total_charges": round(sum(float(t.total_charges) for t in trades), 2),
                    "net_pnl": round(sum(float(t.net_pnl) for t in trades), 2),
                }
            ),
            is_demo_data=is_demo,
        )
    )
    db.commit()
    record_audit_event(db, action="REPORT_PDF_GENERATED", user_id=current_user.id, metadata={"is_demo": is_demo})

    filename = "tradekavach_demo_report.pdf" if is_demo else "tradekavach_trueprofit_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/history")
def list_report_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Report)
        .filter(Report.user_id == current_user.id)
        .order_by(Report.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "report_type": r.report_type,
            "period_start": r.period_start,
            "period_end": r.period_end,
            "summary": json.loads(r.summary_json),
            "is_demo_data": r.is_demo_data,
            "created_at": r.created_at,
        }
        for r in rows
    ]


# --- Phase 5 TradeReport AI static endpoints ---

@router.get("/overview")
def get_reports_overview(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, records = _load_period_trades(db, current_user.id, is_demo, date_from, date_to)
    charge_rows = db.query(Charge).filter(Charge.executed_trade_id.in_([r.id for r in rows])).all() if rows else []

    perf = compute_performance_analysis(records)
    chg = compute_charges_analysis(rows, charge_rows)

    rule = db.query(RiskRule).filter(RiskRule.user_id == current_user.id, RiskRule.is_enabled.is_(True)).first()
    beh = compute_behaviour_summary(
        records,
        journal_count=db.query(TradingJournal).filter(TradingJournal.user_id == current_user.id).count(),
        max_daily_loss_rule=float(rule.max_daily_loss) if rule else 5000.0,
        max_trades_per_day_rule=rule.max_trades_per_day if rule else 10,
        max_consec_losses_rule=rule.max_consecutive_losses if rule else 3,
        cooldown_minutes=rule.cooldown_minutes if rule else 15,
        language=current_user.preferred_language,
    )
    risk_cfg = RiskRuleConfig(
        rule_id=rule.id if rule else "default",
        rule_name=rule.rule_name if rule else "Default",
        is_enabled=True,
        max_daily_loss=Decimal(rule.max_daily_loss) if rule else Decimal("5000"),
        max_trades_per_day=rule.max_trades_per_day if rule else 10,
        max_trades_per_hour=rule.max_trades_per_hour if rule else 4,
        max_consecutive_losses=rule.max_consecutive_losses if rule else 3,
        cooldown_minutes=rule.cooldown_minutes if rule else 15,
        max_position_value=Decimal(rule.max_position_value) if (rule and rule.max_position_value) else None,
        max_position_qty=Decimal(rule.max_position_qty) if (rule and rule.max_position_qty) else None,
        max_total_exposure=Decimal(rule.max_total_exposure) if (rule and rule.max_total_exposure) else None,
        manual_pause_active=rule.manual_pause_active if rule else False,
    )
    alerts = db.query(RiskAlert).filter(RiskAlert.user_id == current_user.id, RiskAlert.is_demo_data == is_demo).all()
    cooldowns = db.query(CooldownSession).filter(CooldownSession.user_id == current_user.id).all()
    risk = compute_risk_summary(records, risk_cfg, alerts, cooldowns)
    scorecard = compute_performance_scorecard(perf, chg, beh, risk)

    reports_count = (
        db.query(GeneratedReport)
        .filter(GeneratedReport.user_id == current_user.id, GeneratedReport.is_demo_data == is_demo)
        .count()
    )
    return {
        "is_demo_data": is_demo,
        "generated_reports_count": reports_count,
        "performance": perf,
        "charges": chg,
        "behaviour": beh,
        "risk": risk,
        "scorecard": scorecard,
    }


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate and persist a Daily, Weekly, Monthly, or Custom TradeReport AI report."""
    try:
        report = build_and_persist_report(
            db=db,
            user=current_user,
            report_type=payload.report_type,
            period_start=payload.period_start,
            period_end=payload.period_end,
            is_demo_data=payload.is_demo_data,
        )
    except ReportValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    record_audit_event(
        db,
        action="TRADEREPORT_GENERATED",
        user_id=current_user.id,
        resource_type="generated_report",
        resource_id=report.id,
        metadata={"report_type": report.report_type, "is_demo": report.is_demo_data},
    )
    return {"id": report.id, "report_type": report.report_type, **json.loads(report.payload_json)}


@router.post("/custom", status_code=status.HTTP_201_CREATED)
def generate_custom_report(
    payload: CustomReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a custom date-range TradeReport AI report."""
    try:
        report = build_and_persist_report(
            db=db,
            user=current_user,
            report_type="CUSTOM",
            period_start=payload.period_start,
            period_end=payload.period_end,
            is_demo_data=payload.is_demo_data,
        )
    except ReportValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    record_audit_event(
        db,
        action="TRADEREPORT_CUSTOM_GENERATED",
        user_id=current_user.id,
        resource_type="generated_report",
        resource_id=report.id,
    )
    return {"id": report.id, **json.loads(report.payload_json)}


@router.get("/performance-score")
def get_performance_score(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ov = get_reports_overview(is_demo=is_demo, date_from=date_from, date_to=date_to, current_user=current_user, db=db)
    return ov["scorecard"]


@router.get("/performance-history")
def get_performance_history(
    is_demo: bool = False,
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(PerformanceScoreHistory)
        .filter(PerformanceScoreHistory.user_id == current_user.id, PerformanceScoreHistory.is_demo_data == is_demo)
        .order_by(PerformanceScoreHistory.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "report_id": r.report_id,
            "period_start": r.period_start,
            "period_end": r.period_end,
            "overall_score": r.overall_score,
            "confidence": r.confidence,
            "components": json.loads(r.components_json),
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/charges-analysis")
def get_charges_analysis(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, _ = _load_period_trades(db, current_user.id, is_demo, date_from, date_to)
    charge_rows = db.query(Charge).filter(Charge.executed_trade_id.in_([r.id for r in rows])).all() if rows else []
    return compute_charges_analysis(rows, charge_rows)


@router.get("/behaviour-summary")
def get_behaviour_summary(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ov = get_reports_overview(is_demo=is_demo, date_from=date_from, date_to=date_to, current_user=current_user, db=db)
    return ov["behaviour"]


@router.get("/risk-summary")
def get_risk_summary(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ov = get_reports_overview(is_demo=is_demo, date_from=date_from, date_to=date_to, current_user=current_user, db=db)
    return ov["risk"]


@router.get("/schedules")
def get_report_schedule(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sched = db.query(ReportSchedule).filter(ReportSchedule.user_id == current_user.id).first()
    if not sched:
        sched = ReportSchedule(user_id=current_user.id)
        db.add(sched)
        db.commit()
        db.refresh(sched)
    return {
        "daily_enabled": sched.daily_enabled,
        "weekly_enabled": sched.weekly_enabled,
        "monthly_enabled": sched.monthly_enabled,
        "timezone": sched.timezone,
        "email_delivery_consented": sched.email_delivery_consented,
        "updated_at": sched.updated_at,
    }


@router.put("/schedules")
def update_report_schedule(
    payload: ReportScheduleUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sched = db.query(ReportSchedule).filter(ReportSchedule.user_id == current_user.id).first()
    if not sched:
        sched = ReportSchedule(user_id=current_user.id)
        db.add(sched)

    if payload.daily_enabled is not None:
        sched.daily_enabled = payload.daily_enabled
    if payload.weekly_enabled is not None:
        sched.weekly_enabled = payload.weekly_enabled
    if payload.monthly_enabled is not None:
        sched.monthly_enabled = payload.monthly_enabled
    if payload.timezone is not None:
        try:
            sched.timezone = validate_timezone(payload.timezone)
        except ReportValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if payload.email_delivery_consented is not None:
        sched.email_delivery_consented = payload.email_delivery_consented

    db.commit()
    db.refresh(sched)
    record_audit_event(db, action="REPORT_SCHEDULE_UPDATED", user_id=current_user.id)
    return {
        "daily_enabled": sched.daily_enabled,
        "weekly_enabled": sched.weekly_enabled,
        "monthly_enabled": sched.monthly_enabled,
        "timezone": sched.timezone,
        "email_delivery_consented": sched.email_delivery_consented,
    }


@router.get("", response_model=ReportListResponse)
def list_generated_reports(
    is_demo: Optional[bool] = Query(default=None),
    report_type: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(GeneratedReport).filter(GeneratedReport.user_id == current_user.id)
    if is_demo is not None:
        query = query.filter(GeneratedReport.is_demo_data == is_demo)
    if report_type:
        query = query.filter(GeneratedReport.report_type == report_type.upper())

    total = query.count()
    rows = query.order_by(GeneratedReport.created_at.desc()).offset(offset).limit(limit).all()

    items = []
    for r in rows:
        p = json.loads(r.payload_json)
        items.append(
            GeneratedReportSummary(
                id=r.id,
                report_type=r.report_type,
                period_start=r.period_start,
                period_end=r.period_end,
                is_demo_data=r.is_demo_data,
                status=r.status,
                calculation_version=r.calculation_version,
                ai_provider=r.ai_provider,
                ai_model=r.ai_model,
                net_pnl=p.get("performance", {}).get("net_pnl", 0.0),
                total_trades=p.get("performance", {}).get("total_trades", 0),
                overall_score=p.get("scorecard", {}).get("overall_score"),
                created_at=r.created_at,
            )
        )
    return ReportListResponse(total=total, limit=limit, offset=offset, items=items)


# --- Parameterized report routes (must stay after static paths) ---

@router.get("/{report_id}")
def get_generated_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = (
        db.query(GeneratedReport)
        .filter(GeneratedReport.id == report_id, GeneratedReport.user_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    return {"id": report.id, "status": report.status, **json.loads(report.payload_json)}


@router.delete("/{report_id}")
def delete_generated_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = (
        db.query(GeneratedReport)
        .filter(GeneratedReport.id == report_id, GeneratedReport.user_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    db.delete(report)
    db.commit()
    record_audit_event(db, action="TRADEREPORT_DELETED", user_id=current_user.id, resource_type="generated_report", resource_id=report_id)
    return {"message": "Report deleted."}


@router.get("/{report_id}/download")
def download_generated_report(
    report_id: str,
    format: str = Query(default="pdf", pattern="^(pdf|csv|xlsx)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = (
        db.query(GeneratedReport)
        .filter(GeneratedReport.id == report_id, GeneratedReport.user_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    payload = json.loads(report.payload_json)
    fmt = format.lower()

    if fmt == "pdf":
        data = export_report_pdf(payload, current_user.full_name)
        media = "application/pdf"
    elif fmt == "csv":
        data = export_report_csv(payload)
        media = "text/csv"
    else:
        data = export_report_xlsx(payload)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    db.add(ReportExportHistory(user_id=current_user.id, report_id=report.id, export_format=fmt.upper()))
    db.commit()
    record_audit_event(
        db,
        action="TRADEREPORT_EXPORTED",
        user_id=current_user.id,
        resource_type="generated_report",
        resource_id=report.id,
        metadata={"format": fmt},
    )

    filename = f"tradekavach_{report.report_type.lower()}_{report.period_start}.{fmt}"
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{report_id}/insights")
def get_report_insights(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = (
        db.query(GeneratedReport)
        .filter(GeneratedReport.id == report_id, GeneratedReport.user_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    rows = db.query(ReportInsight).filter(ReportInsight.report_id == report.id, ReportInsight.user_id == current_user.id).all()
    return [
        {
            "id": r.id,
            "category": r.category,
            "headline": r.headline,
            "narrative": r.narrative,
            "evidence": json.loads(r.evidence_json),
            "provider": r.provider,
            "model_name": r.model_name,
        }
        for r in rows
    ]
