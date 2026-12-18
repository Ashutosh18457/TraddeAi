import json
import logging
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models.entities import AuditLog

logger = logging.getLogger("tradekavach.audit")

SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "api_key",
    "otp",
    "authorization",
    "mfa_secret",
    "storage_path_enc",
}


def redact_metadata(data: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Redact sensitive keys recursively before persisting or logging audit metadata."""
    if not data:
        return data
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if any(sk in k.lower() for sk in SENSITIVE_KEYS):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = redact_metadata(v)
        else:
            cleaned[k] = v
    return cleaned


def record_audit_event(
    db: Session,
    action: str,
    user_id: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> None:
    """Persist a redacted, structured security/data audit log entry."""
    safe_meta = redact_metadata(metadata)
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        metadata_json=json.dumps(safe_meta) if safe_meta else None,
    )
    db.add(entry)
    db.commit()
    logger.info(
        json.dumps(
            {
                "event": action,
                "user_id": user_id,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "ip_address": ip_address,
            }
        )
    )
