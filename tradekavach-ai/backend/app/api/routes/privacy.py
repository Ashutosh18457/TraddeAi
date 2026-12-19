from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.encryption import decrypt_sensitive


def _secure_delete_stored_file(storage_path_enc: str | None) -> None:
    """Safely remove a stored file only if resolved path stays strictly within UPLOAD_DIR."""
    if not storage_path_enc:
        return
    try:
        raw_path = decrypt_sensitive(storage_path_enc)
        if not raw_path:
            return
        base_dir = Path(settings.upload_dir).resolve()
        target = Path(raw_path).resolve()
        if target.is_relative_to(base_dir) and target.is_file():
            target.unlink(missing_ok=True)
    except Exception:
        pass
from app.models.entities import (
    AuditLog,
    BehavioralInsight,
    BehaviourAnalysisSnapshot,
    BrokerAccount,
    Charge,
    CooldownSession,
    DailyPnL,
    DisciplineScoreHistory,
    ExecutedTrade,
    GeneratedReport,
    InsightEvidence,
    OptionAnalysisSession,
    OptionCalculationHistory,
    OptionMarketSnapshot,
    OptionScenarioResult,
    OptionStrategySession,
    PerformanceScoreHistory,
    Report,
    ReportExportHistory,
    ReportGenerationJob,
    ReportInsight,
    ReportSchedule,
    ReportSection,
    RiskAlert,
    RiskDailySnapshot,
    RiskRule,
    RiskRuleEvent,
    RiskRuleHistory,
    TradeFill,
    TradeTag,
    TradingJournal,
    TradingJournalTag,
    Transaction,
    UploadedDocument,
    User,
    UserConsentRecord,
    UserSession,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/privacy", tags=["Privacy & Consent"])


class ConsentUpdateRequest(BaseModel):
    consent_type: str = Field(min_length=3, max_length=64)
    granted: bool


@router.get("/consents")
def list_consents(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(UserConsentRecord)
        .filter(UserConsentRecord.user_id == current_user.id)
        .order_by(UserConsentRecord.granted_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "consent_type": r.consent_type,
            "consent_version": r.consent_version,
            "granted": r.granted,
            "granted_at": r.granted_at,
            "revoked_at": r.revoked_at,
        }
        for r in rows
    ]


@router.post("/consents")
def update_consent(
    payload: ConsentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = UserConsentRecord(
        user_id=current_user.id,
        consent_type=payload.consent_type,
        granted=payload.granted,
        revoked_at=None if payload.granted else datetime.utcnow(),
    )
    db.add(record)
    db.commit()
    record_audit_event(db, action="CONSENT_UPDATED", user_id=current_user.id, metadata={"consent_type": payload.consent_type, "granted": payload.granted})
    return {"status": "recorded", "consent_type": payload.consent_type, "granted": payload.granted}


@router.get("/notice")
def get_privacy_notice():
    """Return structured privacy, retention, and regulatory-readiness disclosures."""
    return {
        "data_controller": "TradeKavach AI",
        "purpose_limitation": "Uploaded tradebooks and optional simulation inputs are processed strictly for user-requested cost accounting, risk monitoring, behavioural analytics, and reporting.",
        "retention_policy": {
            "uploaded_documents_and_trades": "Retained until user-initiated deletion via DELETE /api/v1/privacy/trading-data or account deletion.",
            "security_audit_logs": "Retained for legitimate security incident investigation and statutory auditability (anonymized on account deletion).",
        },
        "regulatory_readiness_note": (
            "Designed with India DPDP Act 2023 and international privacy principles (consent records, "
            "purpose limitation, data minimization, export, and erasure). Formal legal review is required before commercial launch."
        ),
    }


@router.get("/export")
def export_user_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export authenticated user's personal data (excludes password hashes, tokens, and encrypted secrets)."""
    uid = current_user.id
    consents = db.query(UserConsentRecord).filter(UserConsentRecord.user_id == uid).all()
    trades = db.query(ExecutedTrade).filter(ExecutedTrade.user_id == uid, ExecutedTrade.is_demo_data.is_(False)).all()
    journals = db.query(TradingJournal).filter(TradingJournal.user_id == uid).all()
    rules = db.query(RiskRule).filter(RiskRule.user_id == uid).all()

    ip = request.client.host if request.client else None
    record_audit_event(db, action="USER_DATA_EXPORTED", user_id=uid, ip_address=ip)

    return {
        "exported_at": datetime.utcnow(),
        "profile": {
            "id": current_user.id,
            "email": current_user.email,
            "full_name": current_user.full_name,
            "preferred_language": current_user.preferred_language,
            "created_at": current_user.created_at,
        },
        "consents": [
            {"type": c.consent_type, "version": c.consent_version, "granted": c.granted, "granted_at": c.granted_at}
            for c in consents
        ],
        "risk_rules": [
            {"rule_name": r.rule_name, "max_daily_loss": float(r.max_daily_loss), "max_trades_per_day": r.max_trades_per_day}
            for r in rules
        ],
        "trading_journals": [
            {"trade_date": str(j.trade_date), "setup_name": j.setup_name, "notes": j.notes}
            for j in journals
        ],
        "executed_trades_count": len(trades),
    }


@router.delete("/trading-data")
def delete_all_trading_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User-controlled deletion of all uploaded documents, raw files, fills, trades, charges, and reports."""
    uid = current_user.id
    for doc in db.query(UploadedDocument).filter(UploadedDocument.user_id == uid).all():
        _secure_delete_stored_file(doc.storage_path_enc)

    for model in (
        ReportExportHistory,
        ReportGenerationJob,
        ReportInsight,
        ReportSection,
        PerformanceScoreHistory,
        GeneratedReport,
        ReportSchedule,
        OptionCalculationHistory,
        OptionMarketSnapshot,
        OptionScenarioResult,
        OptionStrategySession,
        OptionAnalysisSession,
        RiskAlert,
        RiskRuleEvent,
        RiskDailySnapshot,
        CooldownSession,
        RiskRuleHistory,
        InsightEvidence,
        DisciplineScoreHistory,
        BehaviourAnalysisSnapshot,
        Charge,
        BehavioralInsight,
        TradingJournal,
        TradeTag,
        ExecutedTrade,
        TradeFill,
        Transaction,
        DailyPnL,
        Report,
        UploadedDocument,
        BrokerAccount,
    ):
        db.query(model).filter(model.user_id == uid).delete(synchronize_session=False)
    db.commit()

    ip = request.client.host if request.client else None
    record_audit_event(db, action="USER_DELETED_TRADING_DATA", user_id=uid, ip_address=ip)
    return {"message": "All trading records, uploads, and reports have been permanently deleted."}


@router.delete("/account")
def delete_user_account(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Erase user trading data, revoke all sessions, and delete account while preserving anonymized security audit logs."""
    uid = current_user.id
    for doc in db.query(UploadedDocument).filter(UploadedDocument.user_id == uid).all():
        _secure_delete_stored_file(doc.storage_path_enc)

    db.query(UserSession).filter(UserSession.user_id == uid).update({"is_revoked": True})
    db.query(AuditLog).filter(AuditLog.user_id == uid).update({"user_id": None})
    ip = request.client.host if request.client else None
    record_audit_event(db, action="USER_ACCOUNT_DELETED", user_id=None, resource_type="user", resource_id=uid, ip_address=ip)
    db.delete(current_user)
    db.commit()
    return {"message": "Account and personal financial data permanently deleted; anonymized security audit trails retained."}


@router.get("/audit-logs")
def list_audit_logs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == current_user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": l.id,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "created_at": l.created_at,
        }
        for l in logs
    ]
