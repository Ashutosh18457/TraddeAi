import json
from typing import List
from sqlalchemy.orm import Session

from app.models.entities import RiskAlert
from app.services.risk import RiskAlertCandidate


def persist_deduplicated_alerts(
    db: Session,
    user_id: str,
    risk_rule_id: str | None,
    candidates: List[RiskAlertCandidate],
    is_demo_data: bool,
) -> int:
    """Persist new alerts while strictly preventing duplicate alerts via user+dedupe_key."""
    if not candidates:
        return 0

    existing_keys = {
        row[0]
        for row in db.query(RiskAlert.dedupe_key).filter(RiskAlert.user_id == user_id).all()
    }

    created = 0
    for c in candidates:
        scoped_key = f"{'DEMO' if is_demo_data else 'REAL'}::{c.dedupe_key}"
        if scoped_key in existing_keys:
            continue
        existing_keys.add(scoped_key)
        db.add(
            RiskAlert(
                user_id=user_id,
                risk_rule_id=risk_rule_id,
                dedupe_key=scoped_key[:128],
                triggered_rule=c.triggered_rule[:100],
                actual_value=c.actual_value[:64],
                configured_threshold=c.configured_threshold[:64],
                severity=c.severity,
                resolution_status="OPEN",
                supporting_trade_refs_json=json.dumps(c.supporting_trade_refs[:50]),
                message=c.message,
                is_demo_data=is_demo_data,
            )
        )
        created += 1

    if created:
        db.commit()
    return created


def dispatch_optional_email_notification(user_email: str, alerts_created: int, enabled: bool) -> dict:
    """Hook for transactional email notifications when SMTP is configured."""
    if not enabled or alerts_created == 0:
        return {"sent": False, "reason": "disabled_or_no_new_alerts"}
    # Email provider integration (SMTP/SES/SendGrid) plugs in here when credentials exist.
    return {"sent": False, "reason": "smtp_not_configured", "recipient": user_email, "pending_alerts": alerts_created}
