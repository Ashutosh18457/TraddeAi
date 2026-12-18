from dataclasses import asdict
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.adapters.registry import ADAPTER_REGISTRY, list_broker_capabilities
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.encryption import encrypt_sensitive
from app.models.entities import BrokerAccount, User
from app.services.audit import record_audit_event

router = APIRouter(prefix="/brokers", tags=["Brokers & Adapters"])


class BrokerAccountCreate(BaseModel):
    broker_name: str = Field(pattern="^(angelone|zerodha|upstox|groww)$")
    account_label: str = Field(min_length=2, max_length=100)
    external_client_id: str | None = Field(default=None, max_length=64)


@router.get("/capabilities")
def get_broker_capabilities():
    """List supported broker adapters and whether official API credentials are configured."""
    return [asdict(cap) for cap in list_broker_capabilities()]


@router.get("/accounts")
def list_user_broker_accounts(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List broker profiles linked by the current user (client IDs stay masked)."""
    rows = db.query(BrokerAccount).filter(BrokerAccount.user_id == current_user.id).all()
    return [
        {
            "id": r.id,
            "broker_name": r.broker_name,
            "account_label": r.account_label,
            "integration_mode": r.integration_mode,
            "status": r.status,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
def create_broker_account(
    payload: BrokerAccountCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Register a user-consented broker profile (external ID encrypted at rest)."""
    if payload.broker_name not in ADAPTER_REGISTRY:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported broker.")

    account = BrokerAccount(
        user_id=current_user.id,
        broker_name=payload.broker_name,
        account_label=payload.account_label.strip(),
        external_client_id_enc=encrypt_sensitive(payload.external_client_id),
        integration_mode="MANUAL_UPLOAD",
        status="ACTIVE",
    )
    db.add(account)
    db.commit()
    db.refresh(account)

    record_audit_event(
        db,
        action="BROKER_ACCOUNT_ADDED",
        user_id=current_user.id,
        resource_type="broker_account",
        resource_id=account.id,
    )
    return {
        "id": account.id,
        "broker_name": account.broker_name,
        "account_label": account.account_label,
        "integration_mode": account.integration_mode,
        "status": account.status,
    }
