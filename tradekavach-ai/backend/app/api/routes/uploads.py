import hashlib
import io
import os
import uuid
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.encryption import decrypt_sensitive, encrypt_sensitive
from app.models.entities import (
    Charge,
    DailyPnL,
    ExecutedTrade,
    TradeFill,
    Transaction,
    UploadedDocument,
    User,
)
from app.schemas.trades import ReconcileRequest, UploadResponse
from app.services.audit import record_audit_event
from app.services.parsers import ParsedFill, parse_tradebook_bytes
from app.services.trueprofit import match_fills_fifo, reconcile_contract_note_totals

router = APIRouter(prefix="/uploads", tags=["Tradebook Uploads"])

SAMPLE_DEMO_CSV = b"""symbol,segment,trade_type,quantity,price,order_execution_time,broker
NIFTY26DEC24500CE,FNO_OPT,BUY,75,112.00,2026-12-18 09:22:00,groww
NIFTY26DEC24500CE,FNO_OPT,SELL,75,134.00,2026-12-18 09:38:00,groww
NIFTY26DEC24600PE,FNO_OPT,BUY,75,98.00,2026-12-18 09:50:00,groww
NIFTY26DEC24600PE,FNO_OPT,SELL,75,118.00,2026-12-18 10:12:00,groww
BANKNIFTY26DEC52200CE,FNO_OPT,BUY,30,210.00,2026-12-18 10:25:00,angelone
BANKNIFTY26DEC52200CE,FNO_OPT,SELL,30,245.00,2026-12-18 10:44:00,angelone
NIFTY26DEC24650CE,FNO_OPT,BUY,75,64.00,2026-12-18 13:40:00,groww
NIFTY26DEC24650CE,FNO_OPT,SELL,75,40.00,2026-12-18 13:52:00,groww
NIFTY26DEC24650CE,FNO_OPT,BUY,150,52.00,2026-12-18 13:56:00,groww
NIFTY26DEC24650CE,FNO_OPT,SELL,150,39.00,2026-12-18 14:06:00,groww
BANKNIFTY26DEC52400CE,FNO_OPT,BUY,90,155.00,2026-12-18 14:09:00,angelone
BANKNIFTY26DEC52400CE,FNO_OPT,SELL,90,136.00,2026-12-18 14:21:00,angelone
NIFTY26DEC24550CE,FNO_OPT,BUY,225,68.00,2026-12-18 14:24:00,groww
NIFTY26DEC24550CE,FNO_OPT,SELL,225,70.00,2026-12-18 14:42:00,groww
"""


def _persist_parsed_document(
    db: Session,
    user: User,
    content: bytes,
    filename: str,
    broker_name: str,
    is_demo_data: bool,
) -> UploadResponse:
    parsed = parse_tradebook_bytes(content, filename, default_broker=broker_name)
    if not parsed.fills:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=parsed.errors[0] if parsed.errors else "No valid trade rows found.",
        )

    checksum = hashlib.sha256(content).hexdigest()
    existing_doc = (
        db.query(UploadedDocument)
        .filter(
            UploadedDocument.user_id == user.id,
            UploadedDocument.sha256_checksum == checksum,
            UploadedDocument.is_demo_data == is_demo_data,
        )
        .first()
    )
    if existing_doc is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate tradebook upload detected (matches existing document '{existing_doc.original_filename}').",
        )

    os.makedirs(settings.upload_dir, exist_ok=True)
    safe_ext = ".xlsx" if filename.lower().endswith(".xlsx") else ".csv"
    stored_path = Path(settings.upload_dir) / f"{user.id}_{uuid.uuid4().hex}{safe_ext}"
    stored_path.write_bytes(content)
    doc = UploadedDocument(
        user_id=user.id,
        broker_name=broker_name,
        document_type="DEMO_TRADEBOOK" if is_demo_data else "TRADEBOOK_UPLOAD",
        original_filename=os.path.basename(filename)[:255],
        storage_path_enc=encrypt_sensitive(str(stored_path)) or "",
        sha256_checksum=checksum,
        file_size_bytes=len(content),
        is_demo_data=is_demo_data,
        parse_status="COMPLETED",
        parse_error="; ".join(parsed.errors[:5]) if parsed.errors else None,
        rows_imported=len(parsed.fills),
    )
    db.add(doc)
    db.flush()

    for f in parsed.fills:
        db.add(
            TradeFill(
                user_id=user.id,
                document_id=doc.id,
                broker_name=f.broker_name,
                exchange=f.exchange,
                segment=f.segment,
                symbol=f.symbol,
                side=f.side,
                quantity=f.quantity,
                price=f.price,
                executed_at=f.executed_at,
                external_order_id=f.external_order_id,
                imported_brokerage=f.imported_brokerage,
                imported_statutory_charges=f.imported_statutory_charges,
                is_demo_data=is_demo_data,
            )
        )

    matched_trades, open_legs = match_fills_fifo(parsed.fills)

    for mt in matched_trades:
        et = ExecutedTrade(
            user_id=user.id,
            document_id=doc.id,
            broker_name=mt.broker_name,
            segment=mt.segment,
            symbol=mt.symbol,
            direction=mt.direction,
            quantity=mt.quantity,
            entry_price=mt.entry_price,
            exit_price=mt.exit_price,
            entry_time=mt.entry_time,
            exit_time=mt.exit_time,
            trade_date=mt.trade_date,
            holding_minutes=mt.holding_minutes,
            turnover=mt.turnover,
            gross_pnl=mt.gross_pnl,
            total_charges=mt.total_charges,
            net_pnl=mt.net_pnl,
            breakeven_points=mt.breakeven_points,
            charge_source=mt.charge_source,
            rule_version=mt.rule_version,
            is_demo_data=is_demo_data,
        )
        db.add(et)
        db.flush()

        for ci in mt.charges:
            db.add(
                Charge(
                    user_id=user.id,
                    executed_trade_id=et.id,
                    charge_type=ci.charge_type,
                    amount=ci.amount,
                    source=ci.source,
                    rule_version=ci.rule_version,
                )
            )

        db.add(
            Transaction(
                user_id=user.id,
                document_id=doc.id,
                broker_name=mt.broker_name,
                txn_type="TRADE_NET_SETTLEMENT",
                amount=mt.net_pnl,
                txn_date=mt.trade_date,
                description=f"{mt.symbol} ({mt.direction} {mt.quantity})",
                is_demo_data=is_demo_data,
            )
        )

    _rebuild_daily_pnl(db, user.id, is_demo_data)
    db.commit()

    return UploadResponse(
        document_id=doc.id,
        filename=doc.original_filename,
        broker_name=broker_name,
        is_demo_data=is_demo_data,
        fills_imported=len(parsed.fills),
        closed_trades_matched=len(matched_trades),
        open_legs_remaining=open_legs,
        parse_warnings=parsed.errors,
    )


def _rebuild_daily_pnl(db: Session, user_id: str, is_demo_data: bool) -> None:
    db.query(DailyPnL).filter(DailyPnL.user_id == user_id, DailyPnL.is_demo_data == is_demo_data).delete()
    trades = (
        db.query(ExecutedTrade)
        .filter(ExecutedTrade.user_id == user_id, ExecutedTrade.is_demo_data == is_demo_data)
        .all()
    )
    by_day = defaultdict(lambda: {"count": 0, "wins": 0, "gross": Decimal("0"), "charges": Decimal("0"), "net": Decimal("0")})
    for t in trades:
        bucket = by_day[t.trade_date]
        bucket["count"] += 1
        if t.net_pnl > 0:
            bucket["wins"] += 1
        bucket["gross"] += Decimal(t.gross_pnl)
        bucket["charges"] += Decimal(t.total_charges)
        bucket["net"] += Decimal(t.net_pnl)

    for day, stats in by_day.items():
        db.add(
            DailyPnL(
                user_id=user_id,
                trade_date=day,
                trades_count=stats["count"],
                winning_trades=stats["wins"],
                gross_pnl=stats["gross"],
                total_charges=stats["charges"],
                net_pnl=stats["net"],
                is_demo_data=is_demo_data,
            )
        )


def _validate_upload_content(filename: str, content: bytes) -> None:
    """Validate uploaded file bytes beyond extension/MIME to block spoofing and zip bombs."""
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    lower = filename.lower()
    if lower.endswith(".xlsx"):
        if not content.startswith(b"PK\x03\x04"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid XLSX file signature.")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > 50 * 1024 * 1024:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="XLSX archive exceeds safe uncompressed limit.")
        except zipfile.BadZipFile:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Corrupted or malformed XLSX archive.")
    elif lower.endswith(".csv"):
        if b"\x00" in content:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file contains invalid binary NUL bytes.")


def _secure_delete_stored_file(storage_path_enc: str | None) -> None:
    """Safely remove an uploaded file only if resolved path stays strictly within UPLOAD_DIR."""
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


@router.post("/tradebook", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_tradebook(
    request: Request,
    file: UploadFile = File(...),
    broker_name: str = Form(default="generic"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload a real user CSV or Excel (.xlsx) tradebook for deterministic TrueProfit processing."""
    filename = os.path.basename(file.filename or "")
    if not filename.lower().endswith((".csv", ".xlsx")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .csv or .xlsx files are supported.")

    content = await file.read()
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_bytes // (1024 * 1024)} MB.",
        )
    _validate_upload_content(filename, content)

    result = _persist_parsed_document(db, current_user, content, filename, broker_name.lower(), is_demo_data=False)
    ip = request.client.host if request.client else None
    record_audit_event(
        db,
        action="TRADEBOOK_UPLOADED",
        user_id=current_user.id,
        resource_type="uploaded_document",
        resource_id=result.document_id,
        ip_address=ip,
    )
    return result


@router.post("/demo-dataset", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
def load_demo_dataset(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Load an explicitly isolated demo tradebook (is_demo_data=True). Never mixes with real uploads."""
    existing_demo = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.user_id == current_user.id, UploadedDocument.is_demo_data.is_(True))
        .all()
    )
    for d in existing_demo:
        db.delete(d)
    db.commit()

    return _persist_parsed_document(
        db,
        current_user,
        SAMPLE_DEMO_CSV,
        "demo_expiry_scalper.csv",
        "groww",
        is_demo_data=True,
    )


@router.get("/documents")
def list_documents(is_demo: bool = False, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    docs = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.user_id == current_user.id, UploadedDocument.is_demo_data == is_demo)
        .order_by(UploadedDocument.created_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "filename": d.original_filename,
            "broker_name": d.broker_name,
            "is_demo_data": d.is_demo_data,
            "rows_imported": d.rows_imported,
            "parse_status": d.parse_status,
            "created_at": d.created_at,
        }
        for d in docs
    ]


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = (
        db.query(UploadedDocument)
        .filter(UploadedDocument.id == document_id, UploadedDocument.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    is_demo = doc.is_demo_data
    _secure_delete_stored_file(doc.storage_path_enc)
    db.delete(doc)
    db.flush()
    _rebuild_daily_pnl(db, current_user.id, is_demo)
    db.commit()
    return {"message": "Document and derived trade records deleted."}


@router.post("/reconcile")
def reconcile_document(
    payload: ReconcileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Compare TrueProfit computed totals against contract note summary totals."""
    trades = (
        db.query(ExecutedTrade)
        .filter(ExecutedTrade.document_id == payload.document_id, ExecutedTrade.user_id == current_user.id)
        .all()
    )
    if not trades:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No matched trades for document.")

    computed_gross = sum((Decimal(t.gross_pnl) for t in trades), Decimal("0"))
    computed_charges = sum((Decimal(t.total_charges) for t in trades), Decimal("0"))
    computed_net = sum((Decimal(t.net_pnl) for t in trades), Decimal("0"))

    stated_gross = Decimal(str(payload.stated_gross_pnl)) if payload.stated_gross_pnl is not None else None
    stated_charges = Decimal(str(payload.stated_total_charges)) if payload.stated_total_charges is not None else None

    gross_diff = round(float(computed_gross - stated_gross), 2) if stated_gross is not None else None
    charges_diff = round(float(computed_charges - stated_charges), 2) if stated_charges is not None else None

    return {
        "document_id": payload.document_id,
        "computed_gross_pnl": round(float(computed_gross), 2),
        "computed_total_charges": round(float(computed_charges), 2),
        "computed_net_pnl": round(float(computed_net), 2),
        "gross_discrepancy": gross_diff,
        "charges_discrepancy": charges_diff,
        "reconciled": (gross_diff is None or abs(gross_diff) <= 1.0) and (charges_diff is None or abs(charges_diff) <= 5.0),
    }
