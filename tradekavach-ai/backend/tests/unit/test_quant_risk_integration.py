"""Integration unit tests for Phase 9 ATR sizing and drawdown circuit breaker inside RiskKavach."""

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app.services.behaviour import TradeRecord
from app.services.risk import RiskRuleConfig
from app.services.risk.atr_sizing import evaluate_atr_position_sizing
from app.services.risk.drawdown_breaker import evaluate_drawdown_circuit_breaker
from app.services.risk.risk_engine import evaluate_risk_profile


def _trade(idx: int, net_pnl: float) -> TradeRecord:
    ts = datetime(2026, 12, 10, 10, idx, tzinfo=timezone.utc)
    return TradeRecord(
        id=f"T-{idx}",
        symbol="NIFTY24500CE",
        segment="FNO_OPT",
        broker_name="Zerodha",
        quantity=Decimal("50"),
        turnover=Decimal("10000"),
        gross_pnl=Decimal(str(net_pnl)),
        total_charges=Decimal("0"),
        net_pnl=Decimal(str(net_pnl)),
        entry_time=ts,
        exit_time=ts,
        trade_date=date(2026, 12, 10),
        holding_minutes=5,
    )


def test_atr_sizing_audit_log_and_validation():
    log = []
    res = evaluate_atr_position_sizing(
        atr_fraction=0.02,
        risk_fraction=0.005,
        max_exposure=1.0,
        account_equity=Decimal("100000"),
        symbol="NIFTY50",
        audit_log=log,
    )
    assert res["exposure_fraction"] == pytest.approx(0.125)
    assert res["suggested_notional"] == pytest.approx(12500.0)
    assert len(log) == 1

    with pytest.raises(ValueError):
        evaluate_atr_position_sizing(atr_fraction=0.0)


def test_drawdown_breaker_preserves_records_and_alerts():
    trades = [_trade(1, 10000), _trade(2, -12000), _trade(3, 5000)]
    res = evaluate_drawdown_circuit_breaker(
        trades=trades,
        initial_equity=Decimal("100000"),
        max_drawdown_pct=0.10,
    )
    assert res["halted"] is True
    assert res["status"] == "BREACHED"
    assert res["requires_explicit_reset"] is True
    assert res["trades_preserved"] == 3
    assert res["peak_equity"] == 110000.0
    assert len(res["alerts"]) == 1
    assert res["alerts"][0].rule_code == "DRAWDOWN_CIRCUIT_BREAKER"


def test_risk_engine_backwards_compatible_and_integrated():
    rule = RiskRuleConfig(
        rule_id="R1",
        rule_name="Test Rule",
        is_enabled=True,
        max_daily_loss=Decimal("5000"),
        max_trades_per_day=10,
        max_trades_per_hour=5,
        max_consecutive_losses=3,
        cooldown_minutes=15,
        max_position_value=None,
        max_position_qty=None,
        max_total_exposure=None,
        manual_pause_active=False,
    )
    trades = [_trade(1, 10000), _trade(2, -12000)]

    # Existing call shape unchanged
    legacy = evaluate_risk_profile(trades, rule)
    assert "daily_loss" in legacy
    assert "drawdown_breaker" not in legacy

    # Extended Phase 9 call shape
    extended = evaluate_risk_profile(
        trades,
        rule,
        initial_equity=Decimal("100000"),
        max_drawdown_pct=0.10,
        atr_fraction=0.01,
    )
    assert extended["drawdown_breaker"]["halted"] is True
    assert extended["overall_status"] == "BREACHED"
    assert extended["atr_sizing"]["exposure_fraction"] == pytest.approx(0.25)
