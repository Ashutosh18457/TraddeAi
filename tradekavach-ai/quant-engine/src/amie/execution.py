"""Execution Engine (Paper-Only): Order FSM, duplicate prevention, kill switch & ExecutionAdapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional, Protocol
import uuid

OrderStatus = Literal["NEW", "SUBMITTED", "FILLED", "CANCELLED", "REJECTED"]
OrderSide = Literal["BUY", "SELL"]


class LiveExecutionBlockedError(RuntimeError):
    """Hard safety lock: live broker order execution is strictly forbidden by default."""


class DuplicateOrderError(ValueError):
    """Raised when an idempotency client_order_id has already been submitted."""


@dataclass
class ExecutionOrder:
    order_id: str
    client_order_id: str
    symbol: str
    side: OrderSide
    quantity: float
    price: float
    mode: Literal["paper"] = "paper"
    status: OrderStatus = "NEW"
    fill_price: Optional[float] = None
    reason: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))


class ExecutionAdapter(Protocol):
    """Standardized broker/paper execution adapter interface."""

    mode: str

    def submit(self, order: ExecutionOrder) -> ExecutionOrder:
        ...


class PaperExecutionEngine:
    """Institutional paper order manager with FSM, idempotency, audit log & kill switch."""

    def __init__(self, *, allow_live_execution: bool = False) -> None:
        if allow_live_execution:
            raise LiveExecutionBlockedError(
                "Live broker order execution is disabled in AMIE. Only paper mode is permitted."
            )
        self.mode: Literal["paper"] = "paper"
        self.kill_switch_active: bool = False
        self._orders_by_id: Dict[str, ExecutionOrder] = {}
        self._seen_client_ids: Dict[str, str] = {}
        self.audit_log: List[Dict[str, str]] = []

    def activate_kill_switch(self, reason: str) -> None:
        self.kill_switch_active = True
        self._log("KILL_SWITCH_ACTIVATED", reason)

    def reset_kill_switch(self, reviewed_by: str, reason: str) -> None:
        if not reviewed_by.strip() or not reason.strip():
            raise ValueError("reviewed_by and reason are required to reset the kill switch.")
        self.kill_switch_active = False
        self._log("KILL_SWITCH_RESET", f"by={reviewed_by}; reason={reason}")

    def submit_order(
        self,
        *,
        symbol: str,
        side: OrderSide,
        quantity: float,
        price: float,
        client_order_id: Optional[str] = None,
    ) -> ExecutionOrder:
        cid = client_order_id or str(uuid.uuid4())
        if cid in self._seen_client_ids:
            raise DuplicateOrderError(f"Duplicate client_order_id rejected: {cid}")

        order = ExecutionOrder(
            order_id=str(uuid.uuid4()),
            client_order_id=cid,
            symbol=symbol.upper(),
            side=side,
            quantity=quantity,
            price=price,
        )
        self._seen_client_ids[cid] = order.order_id
        self._orders_by_id[order.order_id] = order

        if self.kill_switch_active:
            order.status = "REJECTED"
            order.reason = "Kill switch is active — all new orders blocked."
            self._touch(order)
            self._log("ORDER_REJECTED", f"{order.order_id}: kill_switch")
            return order

        if quantity <= 0.0 or price <= 0.0:
            order.status = "REJECTED"
            order.reason = "quantity and price must be > 0."
            self._touch(order)
            self._log("ORDER_REJECTED", f"{order.order_id}: invalid_params")
            return order

        order.status = "SUBMITTED"
        self._touch(order)
        # Immediate deterministic paper fill
        order.status = "FILLED"
        order.fill_price = price
        self._touch(order)
        self._log("ORDER_FILLED_PAPER", f"{order.order_id}: {side} {quantity} {symbol} @ {price}")
        return order

    def cancel_order(self, order_id: str) -> ExecutionOrder:
        order = self._orders_by_id.get(order_id)
        if order is None:
            raise KeyError(f"Order not found: {order_id}")
        if order.status in ("FILLED", "REJECTED", "CANCELLED"):
            raise ValueError(f"Cannot cancel order in terminal state: {order.status}")
        order.status = "CANCELLED"
        self._touch(order)
        self._log("ORDER_CANCELLED", order.order_id)
        return order

    def _touch(self, order: ExecutionOrder) -> None:
        order.updated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def _log(self, event: str, detail: str) -> None:
        self.audit_log.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "event": event,
                "detail": detail,
            }
        )
