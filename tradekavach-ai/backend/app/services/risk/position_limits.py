from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from app.services.behaviour import TradeRecord
from app.services.risk import RiskAlertCandidate

TWO = Decimal("0.01")


def _r2(val: Decimal) -> Decimal:
    return val.quantize(TWO, rounding=ROUND_HALF_UP)


def evaluate_position_limits(
    trades: List[TradeRecord],
    max_position_value: Optional[Decimal],
    max_position_qty: Optional[Decimal],
    max_total_exposure: Optional[Decimal],
    rule_name: str,
) -> dict:
    """Monitor per-trade notional size, quantity, total daily exposure, and median deviation."""
    if not trades:
        return {
            "status": "SAFE",
            "max_observed_position_value": 0.0,
            "max_observed_qty": 0.0,
            "max_daily_exposure": 0.0,
            "median_position_value": 0.0,
            "violations": [],
            "alerts": [],
        }

    sizes = sorted(t.turnover / Decimal("2") for t in trades)
    n = len(sizes)
    median_size = sizes[n // 2] if n % 2 == 1 else (sizes[n // 2 - 1] + sizes[n // 2]) / Decimal("2")

    max_obs_val = Decimal("0")
    max_obs_qty = Decimal("0")
    daily_exposure: Dict = defaultdict(Decimal)
    daily_trade_refs: Dict = defaultdict(list)
    violations = []
    alerts: List[RiskAlertCandidate] = []

    for t in trades:
        pos_val = _r2(t.turnover / Decimal("2"))
        if pos_val > max_obs_val:
            max_obs_val = pos_val
        if t.quantity > max_obs_qty:
            max_obs_qty = t.quantity

        daily_exposure[t.trade_date] += pos_val
        daily_trade_refs[t.trade_date].append(t.id)

        if max_position_value is not None and pos_val > max_position_value:
            violations.append(
                {
                    "trade_id": t.id,
                    "symbol": t.symbol,
                    "date": t.trade_date.isoformat(),
                    "type": "MAX_POSITION_VALUE",
                    "observed": float(pos_val),
                    "limit": float(max_position_value),
                }
            )
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"POS_VAL::{t.id}::{max_position_value}",
                    rule_code="POSITION_SIZE",
                    triggered_rule=f"{rule_name} — Max Position Size",
                    actual_value=f"INR {pos_val}",
                    configured_threshold=f"INR {max_position_value}",
                    severity="CRITICAL",
                    supporting_trade_refs=[t.id],
                    event_date=t.trade_date,
                    message=f"Position value INR {pos_val} on {t.symbol} exceeded configured limit INR {max_position_value}.",
                )
            )

        if max_position_qty is not None and t.quantity > max_position_qty:
            violations.append(
                {
                    "trade_id": t.id,
                    "symbol": t.symbol,
                    "date": t.trade_date.isoformat(),
                    "type": "MAX_POSITION_QTY",
                    "observed": float(t.quantity),
                    "limit": float(max_position_qty),
                }
            )
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"POS_QTY::{t.id}::{max_position_qty}",
                    rule_code="POSITION_SIZE",
                    triggered_rule=f"{rule_name} — Max Position Quantity",
                    actual_value=f"{t.quantity} qty",
                    configured_threshold=f"{max_position_qty} qty",
                    severity="WARNING",
                    supporting_trade_refs=[t.id],
                    event_date=t.trade_date,
                    message=f"Quantity {t.quantity} on {t.symbol} exceeded limit {max_position_qty}.",
                )
            )

        if median_size > 0 and pos_val >= median_size * Decimal("2"):
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"POS_DEV::{t.id}",
                    rule_code="POSITION_SIZE",
                    triggered_rule=f"{rule_name} — Unusual Position Size Deviation",
                    actual_value=f"INR {pos_val}",
                    configured_threshold=f"2x median (INR {_r2(median_size * Decimal('2'))})",
                    severity="WARNING",
                    supporting_trade_refs=[t.id],
                    event_date=t.trade_date,
                    message=f"Unusual position size deviation detected on {t.symbol}: INR {pos_val} vs. median INR {_r2(median_size)}.",
                )
            )

    max_daily_exp = Decimal("0")
    for day, exp in daily_exposure.items():
        if exp > max_daily_exp:
            max_daily_exp = exp
        if max_total_exposure is not None and exp > max_total_exposure:
            violations.append(
                {
                    "trade_id": daily_trade_refs[day][-1],
                    "symbol": "DAILY_TOTAL",
                    "date": day.isoformat(),
                    "type": "MAX_TOTAL_EXPOSURE",
                    "observed": float(_r2(exp)),
                    "limit": float(max_total_exposure),
                }
            )
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"DAY_EXP::{day.isoformat()}::{max_total_exposure}",
                    rule_code="POSITION_SIZE",
                    triggered_rule=f"{rule_name} — Max Daily Exposure",
                    actual_value=f"INR {_r2(exp)}",
                    configured_threshold=f"INR {max_total_exposure}",
                    severity="CRITICAL",
                    supporting_trade_refs=daily_trade_refs[day],
                    event_date=day,
                    message=f"Cumulative exposure INR {_r2(exp)} on {day.isoformat()} exceeded INR {max_total_exposure}.",
                )
            )

    status = "BREACHED" if violations else ("WARNING" if alerts else "SAFE")
    return {
        "status": status,
        "max_observed_position_value": float(_r2(max_obs_val)),
        "max_observed_qty": float(max_obs_qty),
        "max_daily_exposure": float(_r2(max_daily_exp)),
        "median_position_value": float(_r2(median_size)),
        "violations": violations,
        "alerts": alerts,
    }
