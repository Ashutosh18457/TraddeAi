import json
from datetime import date, datetime, time
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import (
    CooldownSession,
    ExecutedTrade,
    RiskAlert,
    RiskDailySnapshot,
    RiskRule,
    RiskRuleEvent,
    RiskRuleHistory,
    User,
)
from app.schemas.risk import (
    CooldownStartRequest,
    RiskAlertResponse,
    RiskRuleCreateRequest,
    RiskRuleResponse,
    RiskRuleUpdateRequest,
)
from app.services.audit import record_audit_event
from app.services.behaviour import TradeRecord
from app.services.risk import RiskRuleConfig
from app.services.risk.alert_engine import dispatch_optional_email_notification, persist_deduplicated_alerts
from app.services.risk.cooldown import calculate_expiry, compute_cooldown_state
from app.services.risk.risk_engine import evaluate_risk_profile

router = APIRouter(prefix="/risk", tags=["RiskKavach"])


def _serialize_rule(r: RiskRule) -> RiskRuleResponse:
    return RiskRuleResponse(
        id=r.id,
        rule_name=r.rule_name,
        is_enabled=r.is_enabled,
        max_daily_loss=float(r.max_daily_loss),
        max_trades_per_day=r.max_trades_per_day,
        max_trades_per_hour=r.max_trades_per_hour,
        max_consecutive_losses=r.max_consecutive_losses,
        cooldown_minutes=r.cooldown_minutes,
        max_position_value=float(r.max_position_value) if r.max_position_value is not None else None,
        max_position_qty=float(r.max_position_qty) if r.max_position_qty is not None else None,
        max_total_exposure=float(r.max_total_exposure) if r.max_total_exposure is not None else None,
        manual_pause_active=r.manual_pause_active,
        email_alerts_enabled=r.email_alerts_enabled,
        updated_at=r.updated_at,
    )


def _record_rule_history(db: Session, user_id: str, rule: RiskRule, action: str) -> None:
    db.add(
        RiskRuleHistory(
            user_id=user_id,
            risk_rule_id=rule.id,
            action=action,
            snapshot_json=json.dumps(
                {
                    "rule_name": rule.rule_name,
                    "is_enabled": rule.is_enabled,
                    "max_daily_loss": float(rule.max_daily_loss),
                    "max_trades_per_day": rule.max_trades_per_day,
                    "max_trades_per_hour": rule.max_trades_per_hour,
                    "max_consecutive_losses": rule.max_consecutive_losses,
                    "cooldown_minutes": rule.cooldown_minutes,
                    "max_position_value": float(rule.max_position_value) if rule.max_position_value is not None else None,
                    "manual_pause_active": rule.manual_pause_active,
                }
            ),
        )
    )


def _get_active_cooldown(db: Session, user_id: str) -> Optional[CooldownSession]:
    active = (
        db.query(CooldownSession)
        .filter(CooldownSession.user_id == user_id, CooldownSession.status == "ACTIVE")
        .order_by(CooldownSession.started_at.desc())
        .first()
    )
    if active and active.expires_at <= datetime.utcnow():
        active.status = "COMPLETED"
        active.ended_at = active.expires_at
        db.commit()
        return None
    return active


@router.get("/overview")
def get_risk_overview(
    is_demo: bool = False,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    estimated_open_exposure: float = Query(default=0.0, ge=0.0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Evaluate active self-defined RiskKavach rules over imported or demo trades."""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="date_from must be <= date_to.")

    rules = db.query(RiskRule).filter(RiskRule.user_id == current_user.id).order_by(RiskRule.updated_at.desc()).all()
    if not rules:
        default_rule = RiskRule(user_id=current_user.id)
        db.add(default_rule)
        db.commit()
        db.refresh(default_rule)
        rules = [default_rule]

    primary_rule = next((r for r in rules if r.is_enabled), rules[0])

    query = db.query(ExecutedTrade).filter(
        ExecutedTrade.user_id == current_user.id,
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

    rule_cfg = RiskRuleConfig(
        rule_id=primary_rule.id,
        rule_name=primary_rule.rule_name,
        is_enabled=primary_rule.is_enabled,
        max_daily_loss=Decimal(primary_rule.max_daily_loss),
        max_trades_per_day=primary_rule.max_trades_per_day,
        max_trades_per_hour=primary_rule.max_trades_per_hour,
        max_consecutive_losses=primary_rule.max_consecutive_losses,
        cooldown_minutes=primary_rule.cooldown_minutes,
        max_position_value=Decimal(primary_rule.max_position_value) if primary_rule.max_position_value is not None else None,
        max_position_qty=Decimal(primary_rule.max_position_qty) if primary_rule.max_position_qty is not None else None,
        max_total_exposure=Decimal(primary_rule.max_total_exposure) if primary_rule.max_total_exposure is not None else None,
        manual_pause_active=primary_rule.manual_pause_active,
        email_alerts_enabled=primary_rule.email_alerts_enabled,
    )

    evaluation = evaluate_risk_profile(
        trades=records,
        rule=rule_cfg,
        estimated_open_exposure=Decimal(str(estimated_open_exposure)),
    )

    candidates = evaluation.pop("alert_candidates", [])
    created_alerts = persist_deduplicated_alerts(
        db=db,
        user_id=current_user.id,
        risk_rule_id=primary_rule.id,
        candidates=candidates,
        is_demo_data=is_demo,
    )
    dispatch_optional_email_notification(
        current_user.email, created_alerts, primary_rule.email_alerts_enabled
    )

    # Persist latest daily snapshots & rule events cleanly
    for trend in evaluation.get("adherence_trends", []):
        snap_date = date.fromisoformat(trend["date"])
        existing_snap = (
            db.query(RiskDailySnapshot)
            .filter(
                RiskDailySnapshot.user_id == current_user.id,
                RiskDailySnapshot.snapshot_date == snap_date,
                RiskDailySnapshot.is_demo_data == is_demo,
            )
            .first()
        )
        if existing_snap:
            existing_snap.realized_net_pnl = Decimal(str(trend["realized_net_pnl"]))
            existing_snap.remaining_loss_allowance = Decimal(str(trend["remaining_allowance"]))
            existing_snap.trades_count = trend["trades_count"]
            existing_snap.rules_breached_count = trend["rules_breached"]
            existing_snap.overall_status = trend["status"]
        else:
            db.add(
                RiskDailySnapshot(
                    user_id=current_user.id,
                    snapshot_date=snap_date,
                    realized_net_pnl=Decimal(str(trend["realized_net_pnl"])),
                    remaining_loss_allowance=Decimal(str(trend["remaining_allowance"])),
                    trades_count=trend["trades_count"],
                    max_consecutive_losses=evaluation["loss_streak"]["max_loss_streak"],
                    rules_breached_count=trend["rules_breached"],
                    overall_status=trend["status"],
                    is_demo_data=is_demo,
                )
            )
    for cand in candidates:
        db.add(
            RiskRuleEvent(
                user_id=current_user.id,
                risk_rule_id=primary_rule.id,
                rule_code=cand.rule_code,
                event_status="BREACHED" if cand.severity == "CRITICAL" else "WARNING",
                observed_value=cand.actual_value[:64],
                threshold_value=cand.configured_threshold[:64],
                supporting_trade_ids_json=json.dumps(cand.supporting_trade_refs[:25]),
                is_demo_data=is_demo,
                event_date=cand.event_date,
            )
        )
    db.commit()

    active_cd = _get_active_cooldown(db, current_user.id)
    cooldown_state = compute_cooldown_state(
        active_cd.expires_at if active_cd else None,
        primary_rule.manual_pause_active,
    )

    open_alerts_count = (
        db.query(RiskAlert)
        .filter(
            RiskAlert.user_id == current_user.id,
            RiskAlert.is_demo_data == is_demo,
            RiskAlert.resolution_status == "OPEN",
        )
        .count()
    )

    return {
        "is_demo_data": is_demo,
        "monitoring_notice": "Monitors imported/authorized trade data only. Does not block external broker orders.",
        "active_rule": _serialize_rule(primary_rule),
        "open_alerts_count": open_alerts_count,
        "new_alerts_created": created_alerts,
        "cooldown": {
            **cooldown_state,
            "session_id": active_cd.id if active_cd else None,
            "reason": active_cd.reason if active_cd else None,
            "expires_at": active_cd.expires_at if active_cd else None,
        },
        **evaluation,
    }


@router.get("/rules", response_model=List[RiskRuleResponse])
def list_risk_rules(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(RiskRule).filter(RiskRule.user_id == current_user.id).order_by(RiskRule.updated_at.desc()).all()
    return [_serialize_rule(r) for r in rows]


@router.post("/rules", response_model=RiskRuleResponse, status_code=status.HTTP_201_CREATED)
def create_risk_rule(
    payload: RiskRuleCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = RiskRule(
        user_id=current_user.id,
        rule_name=payload.rule_name.strip(),
        is_enabled=payload.is_enabled,
        max_daily_loss=Decimal(str(payload.max_daily_loss)),
        max_trades_per_day=payload.max_trades_per_day,
        max_trades_per_hour=payload.max_trades_per_hour,
        max_consecutive_losses=payload.max_consecutive_losses,
        cooldown_minutes=payload.cooldown_minutes,
        max_position_value=Decimal(str(payload.max_position_value)) if payload.max_position_value is not None else None,
        max_position_qty=Decimal(str(payload.max_position_qty)) if payload.max_position_qty is not None else None,
        max_total_exposure=Decimal(str(payload.max_total_exposure)) if payload.max_total_exposure is not None else None,
        manual_pause_active=payload.manual_pause_active,
        email_alerts_enabled=payload.email_alerts_enabled,
    )
    db.add(rule)
    db.flush()
    _record_rule_history(db, current_user.id, rule, "CREATED")
    db.commit()
    db.refresh(rule)
    record_audit_event(db, action="RISK_RULE_CREATED", user_id=current_user.id, resource_type="risk_rule", resource_id=rule.id)
    return _serialize_rule(rule)


@router.put("/rules/{rule_id}", response_model=RiskRuleResponse)
def update_risk_rule(
    rule_id: str,
    payload: RiskRuleUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(RiskRule).filter(RiskRule.id == rule_id, RiskRule.user_id == current_user.id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Risk rule not found.")

    if payload.rule_name is not None:
        rule.rule_name = payload.rule_name.strip()
    if payload.is_enabled is not None:
        rule.is_enabled = payload.is_enabled
    if payload.max_daily_loss is not None:
        rule.max_daily_loss = Decimal(str(payload.max_daily_loss))
    if payload.max_trades_per_day is not None:
        rule.max_trades_per_day = payload.max_trades_per_day
    if payload.max_trades_per_hour is not None:
        rule.max_trades_per_hour = payload.max_trades_per_hour
    if payload.max_consecutive_losses is not None:
        rule.max_consecutive_losses = payload.max_consecutive_losses
    if payload.cooldown_minutes is not None:
        rule.cooldown_minutes = payload.cooldown_minutes
    if payload.max_position_value is not None:
        rule.max_position_value = Decimal(str(payload.max_position_value))
    if payload.max_position_qty is not None:
        rule.max_position_qty = Decimal(str(payload.max_position_qty))
    if payload.max_total_exposure is not None:
        rule.max_total_exposure = Decimal(str(payload.max_total_exposure))
    if payload.manual_pause_active is not None:
        rule.manual_pause_active = payload.manual_pause_active
    if payload.email_alerts_enabled is not None:
        rule.email_alerts_enabled = payload.email_alerts_enabled

    rule.updated_at = datetime.utcnow()
    _record_rule_history(db, current_user.id, rule, "UPDATED")
    db.commit()
    db.refresh(rule)
    record_audit_event(db, action="RISK_RULE_UPDATED", user_id=current_user.id, resource_type="risk_rule", resource_id=rule.id)
    return _serialize_rule(rule)


@router.delete("/rules/{rule_id}")
def delete_risk_rule(
    rule_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(RiskRule).filter(RiskRule.id == rule_id, RiskRule.user_id == current_user.id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Risk rule not found.")

    _record_rule_history(db, current_user.id, rule, "DELETED")
    db.delete(rule)
    db.commit()
    record_audit_event(db, action="RISK_RULE_DELETED", user_id=current_user.id, resource_type="risk_rule", resource_id=rule_id)
    return {"message": "Risk rule deleted."}


@router.get("/alerts", response_model=List[RiskAlertResponse])
def list_risk_alerts(
    is_demo: bool = False,
    resolution_status: Optional[str] = Query(default=None, pattern="^(OPEN|ACKNOWLEDGED|RESOLVED)$"),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(RiskAlert).filter(
        RiskAlert.user_id == current_user.id,
        RiskAlert.is_demo_data == is_demo,
    )
    if resolution_status:
        query = query.filter(RiskAlert.resolution_status == resolution_status)

    rows = query.order_by(RiskAlert.triggered_at.desc()).limit(limit).all()
    return [
        RiskAlertResponse(
            id=r.id,
            triggered_rule=r.triggered_rule,
            actual_value=r.actual_value,
            configured_threshold=r.configured_threshold,
            severity=r.severity,
            resolution_status=r.resolution_status,
            supporting_trade_refs=json.loads(r.supporting_trade_refs_json) if r.supporting_trade_refs_json else [],
            message=r.message,
            is_demo_data=r.is_demo_data,
            triggered_at=r.triggered_at,
            acknowledged_at=r.acknowledged_at,
        )
        for r in rows
    ]


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_risk_alert(
    alert_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(RiskAlert).filter(RiskAlert.id == alert_id, RiskAlert.user_id == current_user.id).first()
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")

    alert.resolution_status = "ACKNOWLEDGED"
    alert.acknowledged_at = datetime.utcnow()
    db.commit()
    record_audit_event(db, action="RISK_ALERT_ACKNOWLEDGED", user_id=current_user.id, resource_type="risk_alert", resource_id=alert.id)
    return {"id": alert.id, "resolution_status": alert.resolution_status, "acknowledged_at": alert.acknowledged_at}


@router.get("/cooldown")
def get_cooldown_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rule = db.query(RiskRule).filter(RiskRule.user_id == current_user.id).first()
    active = _get_active_cooldown(db, current_user.id)
    state = compute_cooldown_state(
        active.expires_at if active else None,
        rule.manual_pause_active if rule else False,
    )
    history = (
        db.query(CooldownSession)
        .filter(CooldownSession.user_id == current_user.id)
        .order_by(CooldownSession.started_at.desc())
        .limit(10)
        .all()
    )
    return {
        **state,
        "active_session": (
            {
                "id": active.id,
                "reason": active.reason,
                "duration_minutes": active.duration_minutes,
                "started_at": active.started_at,
                "expires_at": active.expires_at,
                "acknowledged": active.acknowledged,
            }
            if active
            else None
        ),
        "history": [
            {
                "id": h.id,
                "reason": h.reason,
                "duration_minutes": h.duration_minutes,
                "status": h.status,
                "started_at": h.started_at,
                "ended_at": h.ended_at,
            }
            for h in history
        ],
    }


@router.post("/cooldown/start", status_code=status.HTTP_201_CREATED)
def start_cooldown(
    payload: CooldownStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = _get_active_cooldown(db, current_user.id)
    if existing:
        existing.status = "ENDED_EARLY"
        existing.ended_at = datetime.utcnow()

    now = datetime.utcnow()
    expires = calculate_expiry(payload.duration_minutes, start_time=now)
    session = CooldownSession(
        user_id=current_user.id,
        reason=payload.reason.strip(),
        duration_minutes=payload.duration_minutes,
        started_at=now,
        expires_at=expires,
        acknowledged=payload.acknowledged,
        status="ACTIVE",
    )
    db.add(session)

    rule = db.query(RiskRule).filter(RiskRule.user_id == current_user.id).first()
    if rule:
        rule.manual_pause_active = True

    db.commit()
    db.refresh(session)
    record_audit_event(db, action="COOLDOWN_STARTED", user_id=current_user.id, resource_type="cooldown_session", resource_id=session.id)
    return {
        "id": session.id,
        "status": session.status,
        "reason": session.reason,
        "duration_minutes": session.duration_minutes,
        "started_at": session.started_at,
        "expires_at": session.expires_at,
    }


@router.post("/cooldown/end")
def end_cooldown(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    active = _get_active_cooldown(db, current_user.id)
    if active:
        active.status = "ENDED_EARLY"
        active.ended_at = datetime.utcnow()

    rule = db.query(RiskRule).filter(RiskRule.user_id == current_user.id).first()
    if rule:
        rule.manual_pause_active = False

    db.commit()
    record_audit_event(db, action="COOLDOWN_ENDED", user_id=current_user.id)
    return {"message": "Cooldown and manual trading pause ended.", "is_active": False}
