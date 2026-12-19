"""Shared backend test helpers (DB trade seeding without removed /uploads routes)."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.entities import Charge, DailyPnL, ExecutedTrade, TradeFill, Transaction, UploadedDocument, User
from app.services.parsers import parse_tradebook_bytes
from app.services.trueprofit import match_fills_fifo


def seed_trades_from_csv(
    db: Session,
    email: str,
    csv_bytes: bytes,
    *,
    broker_name: str = "groww",
    is_demo_data: bool = False,
) -> int:
    user = db.query(User).filter(User.email == email.lower()).first()
    assert user is not None, f"User {email} not found in test DB"
    parsed = parse_tradebook_bytes(csv_bytes, "automated_feed.csv", default_broker=broker_name)
    assert parsed.fills, f"Failed to parse test fills: {parsed.errors}"

    doc = UploadedDocument(
        user_id=user.id,
        broker_name=broker_name,
        document_type="DEMO_DATASET" if is_demo_data else "AUTOMATED_FEED",
        original_filename="automated_feed.csv",
        storage_path_enc="",
        sha256_checksum=hashlib.sha256(csv_bytes).hexdigest(),
        file_size_bytes=len(csv_bytes),
        is_demo_data=is_demo_data,
        parse_status="COMPLETED",
        rows_imported=len(parsed.fills),
    )
    db.add(doc)
    db.flush()

    for fill in parsed.fills:
        db.add(
            TradeFill(
                user_id=user.id,
                document_id=doc.id,
                broker_name=fill.broker_name,
                symbol=fill.symbol,
                segment=fill.segment,
                exchange=fill.exchange,
                side=fill.side,
                quantity=fill.quantity,
                price=fill.price,
                executed_at=fill.executed_at,
                external_order_id=fill.external_order_id,
                is_demo_data=is_demo_data,
            )
        )

    matched, _ = match_fills_fifo(parsed.fills)
    daily_agg = defaultdict(lambda: {"count": 0, "gross": Decimal("0"), "charges": Decimal("0"), "net": Decimal("0")})
    for m in matched:
        t_row = ExecutedTrade(
            user_id=user.id,
            document_id=doc.id,
            broker_name=m.broker_name,
            symbol=m.symbol,
            segment=m.segment,
            direction=m.direction,
            quantity=m.quantity,
            entry_price=m.entry_price,
            exit_price=m.exit_price,
            entry_time=m.entry_time,
            exit_time=m.exit_time,
            trade_date=m.trade_date,
            holding_minutes=m.holding_minutes,
            turnover=m.turnover,
            gross_pnl=m.gross_pnl,
            total_charges=m.total_charges,
            net_pnl=m.net_pnl,
            breakeven_points=m.breakeven_points,
            charge_source=m.charge_source,
            rule_version=m.rule_version,
            is_demo_data=is_demo_data,
        )
        db.add(t_row)
        db.flush()
        for ch in m.charges:
            db.add(
                Charge(
                    user_id=user.id,
                    executed_trade_id=t_row.id,
                    charge_type=ch.charge_type,
                    amount=ch.amount,
                    source=ch.source,
                    rule_version=m.rule_version,
                )
            )
        db.add(
            Transaction(
                user_id=user.id,
                document_id=doc.id,
                broker_name=m.broker_name,
                txn_type="TRADE_SETTLEMENT",
                amount=m.net_pnl,
                txn_date=m.trade_date,
                is_demo_data=is_demo_data,
            )
        )
        d = m.exit_time.date()
        daily_agg[d]["count"] += 1
        daily_agg[d]["gross"] += m.gross_pnl
        daily_agg[d]["charges"] += m.total_charges
        daily_agg[d]["net"] += m.net_pnl

    for d, vals in daily_agg.items():
        existing_daily = (
            db.query(DailyPnL)
            .filter(DailyPnL.user_id == user.id, DailyPnL.trade_date == d, DailyPnL.is_demo_data == is_demo_data)
            .first()
        )
        if existing_daily:
            existing_daily.trades_count += vals["count"]
            existing_daily.gross_pnl += vals["gross"]
            existing_daily.total_charges += vals["charges"]
            existing_daily.net_pnl += vals["net"]
        else:
            db.add(
                DailyPnL(
                    user_id=user.id,
                    trade_date=d,
                    trades_count=vals["count"],
                    gross_pnl=vals["gross"],
                    total_charges=vals["charges"],
                    net_pnl=vals["net"],
                    is_demo_data=is_demo_data,
                )
            )
    db.commit()
    return len(matched)
