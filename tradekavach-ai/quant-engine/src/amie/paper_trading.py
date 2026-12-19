"""Phase 11 Paper Trading Simulator — zero live broker execution."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
import uuid

import numpy as np

Side = Literal["BUY", "SELL"]


@dataclass
class PaperPosition:
    trade_id: str
    symbol: str
    side: Side
    quantity: float
    entry_price: float
    entry_time: str
    signal_source: str
    entry_cost: float
    exit_price: Optional[float] = None
    exit_time: Optional[str] = None
    exit_cost: float = 0.0
    realized_pnl: Optional[float] = None
    status: Literal["OPEN", "CLOSED"] = "OPEN"

    def unrealized_pnl(self, mark_price: float) -> float:
        if self.status == "CLOSED":
            return 0.0
        direction = 1.0 if self.side == "BUY" else -1.0
        return direction * (mark_price - self.entry_price) * self.quantity - self.entry_cost


@dataclass
class PaperTradingEngine:
    """In-memory paper trading ledger tracking realized/unrealized P&L and risk metrics."""

    initial_equity: float = 100_000.0
    cost_rate_per_side: float = 0.0003
    positions: List[PaperPosition] = field(default_factory=list)
    equity_history: List[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.equity_history:
            self.equity_history.append(self.initial_equity)

    def open_position(
        self,
        *,
        symbol: str,
        side: Side,
        quantity: float,
        entry_price: float,
        signal_source: str = "AMIE_ENSEMBLE",
        timestamp: Optional[str] = None,
    ) -> PaperPosition:
        if quantity <= 0.0 or entry_price <= 0.0:
            raise ValueError("quantity and entry_price must be > 0.")
        ts = timestamp or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        entry_cost = quantity * entry_price * self.cost_rate_per_side
        pos = PaperPosition(
            trade_id=str(uuid.uuid4()),
            symbol=symbol,
            side=side,
            quantity=quantity,
            entry_price=entry_price,
            entry_time=ts,
            signal_source=signal_source,
            entry_cost=entry_cost,
        )
        self.positions.append(pos)
        return pos

    def close_position(
        self,
        trade_id: str,
        *,
        exit_price: float,
        timestamp: Optional[str] = None,
    ) -> PaperPosition:
        if exit_price <= 0.0:
            raise ValueError("exit_price must be > 0.")
        pos = next((p for p in self.positions if p.trade_id == trade_id and p.status == "OPEN"), None)
        if pos is None:
            raise KeyError(f"Open paper position not found: {trade_id}")
        ts = timestamp or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        direction = 1.0 if pos.side == "BUY" else -1.0
        exit_cost = pos.quantity * exit_price * self.cost_rate_per_side
        gross = direction * (exit_price - pos.entry_price) * pos.quantity
        pos.exit_price = exit_price
        pos.exit_time = ts
        pos.exit_cost = exit_cost
        pos.realized_pnl = gross - (pos.entry_cost + exit_cost)
        pos.status = "CLOSED"
        self.equity_history.append(self.equity_history[-1] + pos.realized_pnl)
        return pos

    def summary(self, mark_prices: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
        marks = mark_prices or {}
        closed = [p for p in self.positions if p.status == "CLOSED" and p.realized_pnl is not None]
        open_pos = [p for p in self.positions if p.status == "OPEN"]

        realized = sum(p.realized_pnl or 0.0 for p in closed)
        unrealized = sum(p.unrealized_pnl(marks.get(p.symbol, p.entry_price)) for p in open_pos)
        total_costs = sum(p.entry_cost + p.exit_cost for p in self.positions)

        pnls = np.array([p.realized_pnl for p in closed], dtype=float) if closed else np.array([], dtype=float)
        wins = pnls[pnls > 0.0]
        losses = pnls[pnls < 0.0]
        gross_profit = float(wins.sum()) if wins.size else 0.0
        gross_loss = float(abs(losses.sum())) if losses.size else 0.0
        win_rate = float((pnls > 0.0).mean()) if pnls.size else 0.0
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0.0 else (float("inf") if gross_profit > 0.0 else 0.0)

        eq = np.array(self.equity_history, dtype=float)
        peaks = np.maximum.accumulate(eq)
        max_dd = float(np.max(1.0 - eq / peaks)) if eq.size else 0.0

        return {
            "mode": "paper",
            "live_execution": False,
            "initial_equity": round(self.initial_equity, 4),
            "realized_pnl": round(realized, 4),
            "unrealized_pnl": round(unrealized, 4),
            "total_equity": round(self.initial_equity + realized + unrealized, 4),
            "total_costs": round(total_costs, 4),
            "open_positions": len(open_pos),
            "closed_trades": len(closed),
            "win_rate": round(win_rate, 6),
            "profit_factor": round(profit_factor, 6) if np.isfinite(profit_factor) else "INF",
            "max_drawdown": round(max_dd, 6),
        }
