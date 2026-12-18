import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.entities import (
    Charge,
    CooldownSession,
    ExecutedTrade,
    GeneratedReport,
    OptionAnalysisSession,
    OptionScenarioResult,
    OptionStrategySession,
    PerformanceScoreHistory,
    RiskAlert,
    RiskRule,
    TradingJournal,
    User,
)
from app.services.behaviour import TradeRecord
from app.services.reports.behaviour_summary import compute_behaviour_summary
from app.services.reports.charges_analysis import compute_charges_analysis
from app.services.reports.insight_engine import generate_report_insights
from app.services.reports.monthly_report import build_monthly_comparison
from app.services.reports.options_summary import compute_options_summary
from app.services.reports.performance_analysis import compute_performance_analysis
from app.services.reports.report_validation import validate_report_period
from app.services.reports.risk_summary import compute_risk_summary
from app.services.reports.scorecard import compute_performance_scorecard
from app.services.reports.weekly_report import build_weekly_comparison
from app.services.risk import RiskRuleConfig
from app.models.entities import ReportInsight, ReportSection


def _to_records(rows: list[ExecutedTrade]) -> list[TradeRecord]:
    return [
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


def build_and_persist_report(
    db: Session,
    user: User,
    report_type: str,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
    is_demo_data: bool = False,
) -> GeneratedReport:
    """Assemble and persist a full multi-module TradeReport AI report."""
    rtype, start_d, end_d = validate_report_period(report_type, period_start, period_end)
    start_dt = datetime.combine(start_d, time.min)
    end_dt = datetime.combine(end_d, time.max)

    executed_rows = (
        db.query(ExecutedTrade)
        .filter(
            ExecutedTrade.user_id == user.id,
            ExecutedTrade.is_demo_data == is_demo_data,
            ExecutedTrade.exit_time >= start_dt,
            ExecutedTrade.exit_time <= end_dt,
        )
        .order_by(ExecutedTrade.exit_time.asc())
        .all()
    )
    records = _to_records(executed_rows)

    trade_ids = [t.id for t in executed_rows]
    charge_rows = db.query(Charge).filter(Charge.executed_trade_id.in_(trade_ids)).all() if trade_ids else []

    performance = compute_performance_analysis(records)
    charges = compute_charges_analysis(executed_rows, charge_rows)

    rule = (
        db.query(RiskRule)
        .filter(RiskRule.user_id == user.id, RiskRule.is_enabled.is_(True))
        .order_by(RiskRule.updated_at.desc())
        .first()
    ) or db.query(RiskRule).filter(RiskRule.user_id == user.id).first()

    journal_count = (
        db.query(TradingJournal)
        .filter(
            TradingJournal.user_id == user.id,
            TradingJournal.trade_date >= start_d,
            TradingJournal.trade_date <= end_d,
        )
        .count()
    )

    behaviour = compute_behaviour_summary(
        trades=records,
        journal_count=journal_count,
        max_daily_loss_rule=float(rule.max_daily_loss) if rule else 5000.0,
        max_trades_per_day_rule=rule.max_trades_per_day if rule else 10,
        max_consec_losses_rule=rule.max_consecutive_losses if rule else 3,
        cooldown_minutes=rule.cooldown_minutes if rule else 15,
        language=user.preferred_language,
    )

    rule_cfg = RiskRuleConfig(
        rule_id=rule.id if rule else "default",
        rule_name=rule.rule_name if rule else "Default",
        is_enabled=rule.is_enabled if rule else True,
        max_daily_loss=Decimal(rule.max_daily_loss) if rule else Decimal("5000"),
        max_trades_per_day=rule.max_trades_per_day if rule else 10,
        max_trades_per_hour=rule.max_trades_per_hour if rule else 4,
        max_consecutive_losses=rule.max_consecutive_losses if rule else 3,
        cooldown_minutes=rule.cooldown_minutes if rule else 15,
        max_position_value=Decimal(rule.max_position_value) if (rule and rule.max_position_value is not None) else None,
        max_position_qty=Decimal(rule.max_position_qty) if (rule and rule.max_position_qty is not None) else None,
        max_total_exposure=Decimal(rule.max_total_exposure) if (rule and rule.max_total_exposure is not None) else None,
        manual_pause_active=rule.manual_pause_active if rule else False,
    )

    alerts = (
        db.query(RiskAlert)
        .filter(
            RiskAlert.user_id == user.id,
            RiskAlert.is_demo_data == is_demo_data,
            RiskAlert.triggered_at >= start_dt,
            RiskAlert.triggered_at <= end_dt,
        )
        .all()
    )
    cooldowns = (
        db.query(CooldownSession)
        .filter(
            CooldownSession.user_id == user.id,
            CooldownSession.started_at >= start_dt,
            CooldownSession.started_at <= end_dt,
        )
        .all()
    )
    risk = compute_risk_summary(records, rule_cfg, alerts, cooldowns)

    opt_analyses = (
        db.query(OptionAnalysisSession)
        .filter(
            OptionAnalysisSession.user_id == user.id,
            OptionAnalysisSession.created_at >= start_dt,
            OptionAnalysisSession.created_at <= end_dt,
        )
        .all()
    )
    opt_strategies = (
        db.query(OptionStrategySession)
        .filter(
            OptionStrategySession.user_id == user.id,
            OptionStrategySession.created_at >= start_dt,
            OptionStrategySession.created_at <= end_dt,
        )
        .all()
    )
    opt_scenarios = (
        db.query(OptionScenarioResult)
        .filter(
            OptionScenarioResult.user_id == user.id,
            OptionScenarioResult.created_at >= start_dt,
            OptionScenarioResult.created_at <= end_dt,
        )
        .all()
    )
    options = compute_options_summary(records, opt_analyses, opt_strategies, opt_scenarios)

    comparison = None
    if rtype in ("WEEKLY", "MONTHLY"):
        span_days = (end_d - start_d).days + 1
        prev_end = start_d - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span_days - 1)
        prior_rows = (
            db.query(ExecutedTrade)
            .filter(
                ExecutedTrade.user_id == user.id,
                ExecutedTrade.is_demo_data == is_demo_data,
                ExecutedTrade.exit_time >= datetime.combine(prev_start, time.min),
                ExecutedTrade.exit_time <= datetime.combine(prev_end, time.max),
            )
            .all()
        )
        prior_records = _to_records(prior_rows)
        comparison = (
            build_weekly_comparison(performance, prior_records)
            if rtype == "WEEKLY"
            else build_monthly_comparison(performance, prior_records)
        )

    scorecard = compute_performance_scorecard(performance, charges, behaviour, risk)
    ai_insights = generate_report_insights(
        performance, charges, behaviour, risk, options, comparison=comparison, language=user.preferred_language
    )

    full_payload = {
        "report_type": rtype,
        "period_start": start_d.isoformat(),
        "period_end": end_d.isoformat(),
        "is_demo_data": is_demo_data,
        "calculation_version": "TRADEREPORT_V1",
        "performance": performance,
        "charges": charges,
        "behaviour": behaviour,
        "risk": risk,
        "options": options,
        "comparison": comparison,
        "scorecard": scorecard,
        "ai_insights": ai_insights,
    }

    report = GeneratedReport(
        user_id=user.id,
        report_type=rtype,
        period_start=start_d,
        period_end=end_d,
        is_demo_data=is_demo_data,
        status="COMPLETED",
        calculation_version="TRADEREPORT_V1",
        ai_provider=ai_insights["provider"],
        ai_model=ai_insights["model_name"],
        payload_json=json.dumps(full_payload),
    )
    db.add(report)
    db.flush()

    sections_map = [
        ("PNL", "Profit and Loss Summary", performance),
        ("CHARGES", "Charges Analysis", charges),
        ("BEHAVIOUR", "Behavioural Summary", behaviour),
        ("RISK", "Risk Summary", risk),
        ("OPTIONS", "Options Summary", options),
        ("SCORECARD", "Performance Scorecard", scorecard),
    ]
    for sec_key, title, content in sections_map:
        db.add(
            ReportSection(
                report_id=report.id,
                user_id=user.id,
                section_key=sec_key,
                title=title,
                content_json=json.dumps(content),
            )
        )

    for ins in ai_insights["insights"]:
        db.add(
            ReportInsight(
                report_id=report.id,
                user_id=user.id,
                category=ins["category"],
                headline=ins["headline"][:200],
                narrative=ins["narrative"],
                evidence_json=json.dumps(ins["evidence"]),
                provider=ai_insights["provider"],
                model_name=ai_insights["model_name"],
            )
        )

    db.add(
        PerformanceScoreHistory(
            user_id=user.id,
            report_id=report.id,
            period_start=start_d,
            period_end=end_d,
            is_demo_data=is_demo_data,
            overall_score=scorecard["overall_score"],
            confidence=scorecard["confidence"],
            components_json=json.dumps(scorecard["components"]),
        )
    )

    db.commit()
    db.refresh(report)
    return report
