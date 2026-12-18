from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import ExecutedTrade, TradeTag, TradingJournal, TradingJournalTag, User
from app.schemas.behaviour import (
    JournalCreateRequest,
    JournalEntryResponse,
    JournalListResponse,
    JournalUpdateRequest,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/journal", tags=["Trading Journal"])


def _sync_tags(db: Session, user_id: str, journal: TradingJournal, tag_names: List[str]) -> None:
    db.query(TradingJournalTag).filter(TradingJournalTag.journal_id == journal.id).delete()
    seen = set()
    for raw_name in tag_names:
        clean = raw_name.strip().lower()[:50]
        if not clean or clean in seen:
            continue
        seen.add(clean)
        tag = db.query(TradeTag).filter(TradeTag.user_id == user_id, TradeTag.name == clean).first()
        if not tag:
            tag = TradeTag(user_id=user_id, name=clean)
            db.add(tag)
            db.flush()
        db.add(TradingJournalTag(journal_id=journal.id, tag_id=tag.id))


def _serialize_journal(db: Session, entry: TradingJournal) -> JournalEntryResponse:
    symbol = None
    if entry.executed_trade_id:
        trade = db.query(ExecutedTrade).filter(ExecutedTrade.id == entry.executed_trade_id).first()
        if trade:
            symbol = trade.symbol

    tags = [link.tag.name for link in entry.tag_links if link.tag]
    return JournalEntryResponse(
        id=entry.id,
        executed_trade_id=entry.executed_trade_id,
        trade_symbol=symbol,
        trade_date=entry.trade_date,
        setup_name=entry.setup_name or entry.setup_tag,
        entry_reason=entry.entry_reason,
        exit_reason=entry.exit_reason,
        observations=entry.observations,
        notes=entry.notes,
        rule_followed=entry.rule_followed,
        tags=tags,
        created_at=entry.created_at,
        updated_at=entry.updated_at or entry.created_at,
    )


@router.get("", response_model=JournalListResponse)
def list_journal_entries(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    tag: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List user's trading journal entries with optional date, tag, and pagination filters."""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="date_from must be <= date_to.")

    query = (
        db.query(TradingJournal)
        .options(joinedload(TradingJournal.tag_links).joinedload(TradingJournalTag.tag))
        .filter(TradingJournal.user_id == current_user.id)
    )
    if date_from:
        query = query.filter(TradingJournal.trade_date >= date_from)
    if date_to:
        query = query.filter(TradingJournal.trade_date <= date_to)
    if tag:
        clean_tag = tag.strip().lower()
        query = query.join(TradingJournalTag).join(TradeTag).filter(TradeTag.name == clean_tag)

    total = query.count()
    rows = query.order_by(TradingJournal.trade_date.desc(), TradingJournal.created_at.desc()).offset(offset).limit(limit).all()

    return JournalListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_serialize_journal(db, r) for r in rows],
    )


@router.post("", response_model=JournalEntryResponse, status_code=status.HTTP_201_CREATED)
def create_journal_entry(
    payload: JournalCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new trading journal entry linked optionally to an ExecutedTrade owned by the user."""
    resolved_date = payload.trade_date or date.today()
    if payload.executed_trade_id:
        trade = (
            db.query(ExecutedTrade)
            .filter(ExecutedTrade.id == payload.executed_trade_id, ExecutedTrade.user_id == current_user.id)
            .first()
        )
        if not trade:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Referenced trade not found.")
        if not payload.trade_date:
            resolved_date = trade.trade_date

    entry = TradingJournal(
        user_id=current_user.id,
        executed_trade_id=payload.executed_trade_id,
        trade_date=resolved_date,
        setup_tag=payload.setup_name,
        setup_name=payload.setup_name,
        entry_reason=payload.entry_reason,
        exit_reason=payload.exit_reason,
        observations=payload.observations,
        notes=payload.notes.strip(),
        rule_followed=payload.rule_followed,
    )
    db.add(entry)
    db.flush()
    _sync_tags(db, current_user.id, entry, payload.tags)
    db.commit()
    db.refresh(entry)

    record_audit_event(db, action="JOURNAL_CREATED", user_id=current_user.id, resource_type="trading_journal", resource_id=entry.id)
    return _serialize_journal(db, entry)


@router.put("/{journal_id}", response_model=JournalEntryResponse)
def update_journal_entry(
    journal_id: str,
    payload: JournalUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update an existing trading journal entry owned by the authenticated user."""
    entry = (
        db.query(TradingJournal)
        .filter(TradingJournal.id == journal_id, TradingJournal.user_id == current_user.id)
        .first()
    )
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Journal entry not found.")

    if payload.executed_trade_id is not None:
        if payload.executed_trade_id != "":
            trade = (
                db.query(ExecutedTrade)
                .filter(ExecutedTrade.id == payload.executed_trade_id, ExecutedTrade.user_id == current_user.id)
                .first()
            )
            if not trade:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Referenced trade not found.")
        entry.executed_trade_id = payload.executed_trade_id or None
    if payload.trade_date is not None:
        entry.trade_date = payload.trade_date
    if payload.setup_name is not None:
        entry.setup_name = payload.setup_name
        entry.setup_tag = payload.setup_name
    if payload.entry_reason is not None:
        entry.entry_reason = payload.entry_reason
    if payload.exit_reason is not None:
        entry.exit_reason = payload.exit_reason
    if payload.observations is not None:
        entry.observations = payload.observations
    if payload.notes is not None:
        entry.notes = payload.notes.strip()
    if payload.rule_followed is not None:
        entry.rule_followed = payload.rule_followed
    if payload.tags is not None:
        _sync_tags(db, current_user.id, entry, payload.tags)

    entry.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(entry)

    record_audit_event(db, action="JOURNAL_UPDATED", user_id=current_user.id, resource_type="trading_journal", resource_id=entry.id)
    return _serialize_journal(db, entry)


@router.delete("/{journal_id}")
def delete_journal_entry(
    journal_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a trading journal entry owned by the authenticated user."""
    entry = (
        db.query(TradingJournal)
        .filter(TradingJournal.id == journal_id, TradingJournal.user_id == current_user.id)
        .first()
    )
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Journal entry not found.")

    db.delete(entry)
    db.commit()
    record_audit_event(db, action="JOURNAL_DELETED", user_id=current_user.id, resource_type="trading_journal", resource_id=journal_id)
    return {"message": "Journal entry deleted."}
