import json
from datetime import date, datetime, time
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import (
    BehavioralInsight,
    BehaviourAnalysisSnapshot,
    DisciplineScoreHistory,
    ExecutedTrade,
    InsightEvidence,
    RiskRule,
    TradingJournal,
    User,
)
from app.schemas.behaviour import BehaviourOverviewResponse
from app.services.audit import record_audit_event
from app.services.behaviour import TradeRecord
from app.services.behaviour.insights_engine import run_full_behaviour_analysis
from app.services.behaviour.overtrading import analyze_overtrading
from app.services.behaviour.position_sizing import analyze_position_sizing
from app.services.behaviour.revenge_patterns import analyze_revenge_patterns
from app.services.behaviour.scoring import compute_discipline_score
from app.services.behaviour.time_analysis import analyze_time_performance
from app.services.behaviour.win_loss_analysis import analyze_win_loss

router = APIRouter(prefix="/behaviour", tags=["TradingMirror AI"])


def _validate_dates(date_from: Optional[date], date_to: Optional[date]) -> None:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from must be less than or equal to date_to.",
        )


def _load_user_trades(
    db: Session,
    user_id: str,
    is_demo: bool,
    date_from: Optional[date],
    date_to: Optional[date],
) -> tuple[list[TradeRecord], RiskRule | None, int]:
    _validate_dates(date_from, date_to)

    query = db.query(ExecutedTrade).filter(
        ExecutedTrade.user_id == user_id,
        ExecutedTrade.is_demo_data == is_demo,
    )
    if date_from:
        query = query.filter(ExecutedTrade.exit_time >= datetime.combine(date_from, time.min))
    if date_to:
        query = query.filter(ExecutedTrade.exit_time <= datetime.combine(date_to, time.max))

    rows = query.order_by(ExecutedTrade.exit_time.asc()).limit(5000).all()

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

    rule = db.query(RiskRule).filter(RiskRule.user_id == user_id).first()

    j_query = db.query(TradingJournal).filter(TradingJournal.user_id == user_id)
    if date_from:
        j_query = j_query.filter(TradingJournal.trade_date >= date_from)
    if date_to:
        j_query = j_query.filter(TradingJournal.trade_date <= date_to)
    journal_count = j_query.count()

    return records, rule, journal_count


def _persist_snapshot_and_evidence(
    db: Session,
    user: User,
    is_demo: bool,
    date_from: Optional[date],
    date_to: Optional[date],
    analysis: dict,
) -> None:
    if analysis["total_trades_analyzed"] == 0:
        return

    snapshot = BehaviourAnalysisSnapshot(
        user_id=user.id,
        date_from=date_from,
        date_to=date_to,
        is_demo_data=is_demo,
        trades_analyzed=analysis["total_trades_analyzed"],
        snapshot_json=json.dumps(
            {
                "win_rate": analysis["win_loss"].get("win_rate"),
                "overtrading_days": len(analysis["overtrading"].get("overtrading_days", [])),
                "revenge_events": analysis["revenge_patterns"].get("flagged_events_count"),
            }
        ),
    )
    db.add(snapshot)
    db.flush()

    disc = analysis["discipline_score"]
    db.add(
        DisciplineScoreHistory(
            user_id=user.id,
            snapshot_id=snapshot.id,
            date_from=date_from,
            date_to=date_to,
            is_demo_data=is_demo,
            score=disc.get("score"),
            confidence=disc.get("confidence", "INSUFFICIENT"),
            components_json=json.dumps(disc.get("components", [])),
        )
    )

    for ev in analysis["revenge_patterns"].get("events", [])[:10]:
        insight = BehavioralInsight(
            user_id=user.id,
            executed_trade_id=ev["trade_id"],
            pattern_code="POSSIBLE_REVENGE_PATTERN",
            severity="WARNING",
            observation_text=f"{ev['label']} on {ev['symbol']} ({ev['interval_minutes']} min after loss, {ev['size_multiplier']}x size).",
            supporting_metrics_json=json.dumps(ev),
            is_demo_data=is_demo,
        )
        db.add(insight)
        db.flush()
        db.add(
            InsightEvidence(
                user_id=user.id,
                insight_id=insight.id,
                executed_trade_id=ev["trade_id"],
                metric_name="interval_minutes_and_size_multiplier",
                metric_value=f"{ev['interval_minutes']}m / {ev['size_multiplier']}x",
                baseline_value="15m / 1.25x",
                detail_text=f"Previous trade net P&L was INR {ev['previous_trade_net_pnl']}.",
            )
        )

    db.commit()


@router.get("/overview", response_model=BehaviourOverviewResponse)
def get_behaviour_overview(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    save_snapshot: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Comprehensive TradingMirror AI overview combining all behavioural analytics modules."""
    trades, rule, journal_count = _load_user_trades(db, current_user.id, is_demo, date_from, date_to)
    analysis = run_full_behaviour_analysis(
        trades=trades,
        journal_count=journal_count,
        max_daily_loss_rule=float(rule.max_daily_loss) if rule else 5000.0,
        max_trades_per_day_rule=rule.max_trades_per_day if rule else 10,
        max_consec_losses_rule=rule.max_consecutive_losses if rule else 3,
        cooldown_minutes=rule.cooldown_minutes if rule else 15,
        language=current_user.preferred_language,
    )

    if save_snapshot:
        _persist_snapshot_and_evidence(db, current_user, is_demo, date_from, date_to, analysis)
        record_audit_event(db, action="BEHAVIOUR_SNAPSHOT_SAVED", user_id=current_user.id, metadata={"is_demo": is_demo})

    return BehaviourOverviewResponse(
        is_demo_data=is_demo,
        date_from=date_from,
        date_to=date_to,
        **analysis,
    )


@router.get("/overtrading")
def get_overtrading_analysis(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trades, rule, _ = _load_user_trades(db, current_user.id, is_demo, date_from, date_to)
    return analyze_overtrading(trades, max_trades_per_day_rule=rule.max_trades_per_day if rule else 10)


@router.get("/revenge-patterns")
def get_revenge_patterns(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trades, rule, _ = _load_user_trades(db, current_user.id, is_demo, date_from, date_to)
    return analyze_revenge_patterns(trades, cooldown_minutes=rule.cooldown_minutes if rule else 15)


@router.get("/position-sizing")
def get_position_sizing(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trades, _, _ = _load_user_trades(db, current_user.id, is_demo, date_from, date_to)
    return analyze_position_sizing(trades)


@router.get("/win-loss")
def get_win_loss(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trades, _, _ = _load_user_trades(db, current_user.id, is_demo, date_from, date_to)
    return analyze_win_loss(trades)


@router.get("/time-analysis")
def get_time_analysis(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trades, _, _ = _load_user_trades(db, current_user.id, is_demo, date_from, date_to)
    return analyze_time_performance(trades)


@router.get("/discipline-score")
def get_discipline_score(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trades, rule, journal_count = _load_user_trades(db, current_user.id, is_demo, date_from, date_to)
    over = analyze_overtrading(trades, max_trades_per_day_rule=rule.max_trades_per_day if rule else 10)
    rev = analyze_revenge_patterns(trades, cooldown_minutes=rule.cooldown_minutes if rule else 15)
    sz = analyze_position_sizing(trades)
    wl = analyze_win_loss(trades)
    tp = analyze_time_performance(trades)

    return compute_discipline_score(
        total_trades=len(trades),
        overtrading=over,
        revenge=rev,
        sizing=sz,
        win_loss=wl,
        journal_count=journal_count,
        max_daily_loss_rule=float(rule.max_daily_loss) if rule else 5000.0,
        max_consec_losses_rule=rule.max_consecutive_losses if rule else 3,
        daily_series=tp.get("daily", []),
    )
