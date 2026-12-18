from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import Charge, DailyPnL, ExecutedTrade, User
from app.schemas.trades import (
    ChargeBreakdownItem,
    DashboardSummaryResponse,
    ExecutedTradeResponse,
    PreTradeSimulationRequest,
)
from app.services.trueprofit import compute_round_trip_charges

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
