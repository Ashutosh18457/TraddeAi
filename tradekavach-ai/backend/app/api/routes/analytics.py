import hashlib
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import Charge, DailyPnL, ExecutedTrade, TradeFill, Transaction, UploadedDocument, User
from app.schemas.trades import (
    ChargeBreakdownItem,
    DashboardSummaryResponse,
    ExecutedTradeResponse,
    PreTradeSimulationRequest,
)
from app.services.parsers import parse_tradebook_bytes
from app.services.trueprofit import compute_round_trip_charges, match_fills_fifo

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

router = APIRouter(prefix="/analytics", tags=["TrueProfit Analytics"])


@router.get("/dashboard", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    is_demo: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return TrueProfit dashboard metrics strictly segregated by real vs. demo dataset."""
    trades = (
        db.query(ExecutedTrade)
        .filter(ExecutedTrade.user_id == current_user.id, ExecutedTrade.is_demo_data == is_demo)
        .order_by(ExecutedTrade.exit_time.asc())
        .all()
    )

    total_trades = len(trades)
    winning = sum(1 for t in trades if float(t.net_pnl) > 0)
    losing = total_trades - winning
    win_rate = round((winning / total_trades) * 100, 2) if total_trades else 0.0

    gross_pnl = round(sum(float(t.gross_pnl) for t in trades), 2)
    total_charges = round(sum(float(t.total_charges) for t in trades), 2)
    net_pnl = round(sum(float(t.net_pnl) for t in trades), 2)
    charges_pct = round((total_charges / gross_pnl) * 100, 2) if gross_pnl > 0 else None

    trade_ids = [t.id for t in trades]
    charges_breakdown: dict[str, float] = defaultdict(float)
    charge_sources: dict[str, int] = defaultdict(int)

    for t in trades:
        charge_sources[t.charge_source] += 1

    if trade_ids:
        charge_rows = db.query(Charge).filter(Charge.executed_trade_id.in_(trade_ids)).all()
        for c in charge_rows:
            charges_breakdown[c.charge_type] += float(c.amount)

    charges_breakdown = {k: round(v, 2) for k, v in charges_breakdown.items()}

    daily_rows = (
        db.query(DailyPnL)
        .filter(DailyPnL.user_id == current_user.id, DailyPnL.is_demo_data == is_demo)
        .order_by(DailyPnL.trade_date.asc())
        .all()
    )
    daily_series = [
        {
            "date": str(d.trade_date),
            "trades_count": d.trades_count,
            "gross_pnl": round(float(d.gross_pnl), 2),
            "total_charges": round(float(d.total_charges), 2),
            "net_pnl": round(float(d.net_pnl), 2),
        }
        for d in daily_rows
    ]

    cum_gross = 0.0
    cum_net = 0.0
    equity_curve = []
    for idx, t in enumerate(trades, start=1):
        cum_gross += float(t.gross_pnl)
        cum_net += float(t.net_pnl)
        equity_curve.append(
            {
                "index": idx,
                "symbol": t.symbol,
                "exit_time": t.exit_time.isoformat(),
                "cumulative_gross": round(cum_gross, 2),
                "cumulative_net": round(cum_net, 2),
            }
        )

    return DashboardSummaryResponse(
        is_demo_data=is_demo,
        total_trades=total_trades,
        winning_trades=winning,
        losing_trades=losing,
        win_rate=win_rate,
        gross_pnl=gross_pnl,
        total_charges=total_charges,
        net_pnl=net_pnl,
        charges_pct_of_gross=charges_pct,
        charges_breakdown=charges_breakdown,
        charge_sources=dict(charge_sources),
        daily_series=daily_series,
        equity_curve=equity_curve,
    )


@router.get("/trades", response_model=List[ExecutedTradeResponse])
def list_executed_trades(
    is_demo: bool = False,
    limit: int = 200,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ExecutedTrade)
        .filter(ExecutedTrade.user_id == current_user.id, ExecutedTrade.is_demo_data == is_demo)
        .order_by(ExecutedTrade.exit_time.desc())
        .limit(min(limit, 500))
        .all()
    )
    return [
        ExecutedTradeResponse(
            id=r.id,
            symbol=r.symbol,
            segment=r.segment,
            broker_name=r.broker_name,
            direction=r.direction,
            quantity=float(r.quantity),
            entry_price=float(r.entry_price),
            exit_price=float(r.exit_price),
            entry_time=r.entry_time,
            exit_time=r.exit_time,
            holding_minutes=r.holding_minutes,
            turnover=float(r.turnover),
            gross_pnl=float(r.gross_pnl),
            total_charges=float(r.total_charges),
            net_pnl=float(r.net_pnl),
            breakeven_points=float(r.breakeven_points),
            charge_source=r.charge_source,
            rule_version=r.rule_version,
            is_demo_data=r.is_demo_data,
        )
        for r in rows
    ]


@router.get("/trades/{trade_id}/charges", response_model=List[ChargeBreakdownItem])
def get_trade_charges(
    trade_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trade = (
        db.query(ExecutedTrade)
        .filter(ExecutedTrade.id == trade_id, ExecutedTrade.user_id == current_user.id)
        .first()
    )
    if not trade:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trade not found.")
    rows = db.query(Charge).filter(Charge.executed_trade_id == trade.id).all()
    return [
        ChargeBreakdownItem(
            charge_type=c.charge_type,
            amount=float(c.amount),
            source=c.source,
            rule_version=c.rule_version,
        )
        for c in rows
    ]


@router.post("/simulate-breakeven")
def simulate_breakeven(payload: PreTradeSimulationRequest):
    """Deterministic pre-trade charge and breakeven calculation using versioned NSE rules."""
    t_date = payload.trade_date or date.today()
    qty = Decimal(str(payload.quantity))
    entry = Decimal(str(payload.entry_price))
    exit_p = Decimal(str(payload.expected_exit_price))

    turnover, gross_pnl, total_charges, net_pnl, charge_source, rule_version, items = (
        compute_round_trip_charges(
            segment=payload.segment,
            trade_date=t_date,
            quantity=qty,
            buy_price=entry,
            sell_price=exit_p,
        )
    )
    breakeven_pts = round(float(total_charges / qty), 2)
    return {
        "segment": payload.segment,
        "rule_version": rule_version,
        "charge_source": charge_source,
        "turnover": round(float(turnover), 2),
        "gross_pnl": round(float(gross_pnl), 2),
        "total_charges": round(float(total_charges), 2),
        "net_pnl": round(float(net_pnl), 2),
        "breakeven_points": breakeven_pts,
        "breakeven_exit_price": round(float(entry) + breakeven_pts, 2),
        "items": [{"charge_type": i.charge_type, "amount": float(i.amount), "source": i.source} for i in items],
    }


@router.post("/demo-dataset", status_code=status.HTTP_201_CREATED)
def load_isolated_demo_dataset(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Load an explicitly isolated demo dataset (is_demo_data=True). Never mixes with real data."""
    existing_demo = (
        db.query(ExecutedTrade)
        .filter(ExecutedTrade.user_id == current_user.id, ExecutedTrade.is_demo_data == True)  # noqa: E712
        .count()
    )
    if existing_demo > 0:
        return {"is_demo_data": True, "closed_trades_matched": existing_demo}

    parsed = parse_tradebook_bytes(SAMPLE_DEMO_CSV, "demo_sample.csv", default_broker="groww")
    doc = UploadedDocument(
        user_id=current_user.id,
        broker_name="groww",
        document_type="DEMO_TRADEBOOK",
        original_filename="demo_sample.csv",
        storage_path_enc="",
        sha256_checksum=hashlib.sha256(SAMPLE_DEMO_CSV).hexdigest(),
        file_size_bytes=len(SAMPLE_DEMO_CSV),
        is_demo_data=True,
        parse_status="COMPLETED",
        rows_imported=len(parsed.fills),
    )
    db.add(doc)
    db.flush()

    for fill in parsed.fills:
        db.add(
            TradeFill(
                user_id=current_user.id,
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
                is_demo_data=True,
            )
        )

    matched, _ = match_fills_fifo(parsed.fills)
    daily_agg = defaultdict(lambda: {"count": 0, "gross": Decimal("0"), "charges": Decimal("0"), "net": Decimal("0")})
    for m in matched:
        t_row = ExecutedTrade(
            user_id=current_user.id,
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
            is_demo_data=True,
        )
        db.add(t_row)
        db.flush()
        for ch in m.charges:
            db.add(
                Charge(
                    user_id=current_user.id,
                    executed_trade_id=t_row.id,
                    charge_type=ch.charge_type,
                    amount=ch.amount,
                    source=ch.source,
                    rule_version=m.rule_version,
                )
            )
        db.add(
            Transaction(
                user_id=current_user.id,
                document_id=doc.id,
                broker_name=m.broker_name,
                txn_type="TRADE_SETTLEMENT",
                amount=m.net_pnl,
                txn_date=m.trade_date,
                is_demo_data=True,
            )
        )
        d = m.exit_time.date()
        daily_agg[d]["count"] += 1
        daily_agg[d]["gross"] += m.gross_pnl
        daily_agg[d]["charges"] += m.total_charges
        daily_agg[d]["net"] += m.net_pnl

    for d, vals in daily_agg.items():
        db.add(
            DailyPnL(
                user_id=current_user.id,
                trade_date=d,
                trades_count=vals["count"],
                gross_pnl=vals["gross"],
                total_charges=vals["charges"],
                net_pnl=vals["net"],
                is_demo_data=True,
            )
        )
    db.commit()
    return {"is_demo_data": True, "closed_trades_matched": len(matched)}
