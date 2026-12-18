from datetime import date, datetime, timedelta
from decimal import Decimal

from app.services.behaviour import TradeRecord
from app.services.risk import RiskRuleConfig
from app.services.risk.cooldown import calculate_expiry, compute_cooldown_state
from app.services.risk.daily_loss import evaluate_daily_loss
from app.services.risk.loss_streak import evaluate_loss_streak
from app.services.risk.position_limits import evaluate_position_limits
from app.services.risk.risk_engine import evaluate_risk_profile
from app.services.risk.trade_frequency import evaluate_trade_frequency


def _mk_trade(idx: int, day: date, hm_in: tuple[int, int], hm_out: tuple[int, int], qty: str, turnover: str, net_pnl: str) -> TradeRecord:
    return TradeRecord(
        id=f"r-trade-{idx}",
        symbol="NIFTY26DEC24500CE",
        segment="FNO_OPT",
        broker_name="groww",
        quantity=Decimal(qty),
        turnover=Decimal(turnover),
        gross_pnl=Decimal(net_pnl) + Decimal("50"),
        total_charges=Decimal("50"),
        net_pnl=Decimal(net_pnl),
        entry_time=datetime(day.year, day.month, day.day, hm_in[0], hm_in[1]),
        exit_time=datetime(day.year, day.month, day.day, hm_out[0], hm_out[1]),
        trade_date=day,
        holding_minutes=10,
    )


def test_daily_loss_threshold_and_allowance():
    d = date(2026, 12, 18)
    trades = [
        _mk_trade(1, d, (9, 20), (9, 30), "75", "15000", "-1600"),
        _mk_trade(2, d, (10, 0), (10, 15), "75", "15000", "-600"),
    ]
    res = evaluate_daily_loss(trades, max_daily_loss=Decimal("2000.00"), rule_name="Default")
    assert res["status"] == "BREACHED"
    assert res["daily_realized_net_pnl"] == -2200.0
    assert res["remaining_loss_allowance"] == 0.0
    assert res["violations_count"] == 1
    assert len(res["alerts"]) == 1

    # Warning at 80% of 2000
    warn_res = evaluate_daily_loss([trades[0]], max_daily_loss=Decimal("2000.00"), rule_name="Default")
    assert warn_res["status"] == "WARNING"
    assert warn_res["remaining_loss_allowance"] == 400.0


def test_consecutive_loss_streak():
    d = date(2026, 12, 18)
    trades = [
        _mk_trade(1, d, (9, 20), (9, 30), "75", "10000", "-400"),
        _mk_trade(2, d, (9, 40), (9, 50), "75", "10000", "-500"),
        _mk_trade(3, d, (10, 0), (10, 10), "75", "10000", "-300"),
    ]
    res = evaluate_loss_streak(trades, max_consecutive_losses=3, cooldown_minutes=30, rule_name="Default")
    assert res["status"] == "BREACHED"
    assert res["max_loss_streak"] == 3
    assert res["cooldown_recommended"] is True
    assert len(res["alerts"]) == 1


def test_position_limits_and_trade_frequency():
    d = date(2026, 12, 18)
    trades = [
        _mk_trade(1, d, (9, 20), (9, 25), "75", "10000", "-200"),
        _mk_trade(2, d, (9, 30), (9, 35), "75", "10000", "-200"),
        _mk_trade(3, d, (9, 40), (9, 45), "300", "60000", "-1000"),
    ]
    pos = evaluate_position_limits(
        trades,
        max_position_value=Decimal("25000"),
        max_position_qty=Decimal("150"),
        max_total_exposure=Decimal("35000"),
        rule_name="Default",
    )
    assert pos["status"] == "BREACHED"
    assert len(pos["violations"]) >= 3  # value, qty, and daily exposure

    freq = evaluate_trade_frequency(
        trades,
        max_trades_per_day=2,
        max_trades_per_hour=2,
        cooldown_minutes=15,
        rule_name="Default",
    )
    assert freq["status"] == "BREACHED"
    assert len(freq["daily_violations"]) == 1
    assert len(freq["hourly_violations"]) == 1


def test_cooldown_activation_and_expiry():
    now = datetime(2026, 12, 18, 11, 0, 0)
    expires = calculate_expiry(30, start_time=now)
    active = compute_cooldown_state(expires, manual_pause_active=True, now=now + timedelta(minutes=10))
    assert active["is_active"] is True
    assert active["remaining_seconds"] == 1200
    assert active["expired"] is False

    expired = compute_cooldown_state(expires, manual_pause_active=False, now=now + timedelta(minutes=35))
    assert expired["expired"] is True
    assert expired["remaining_seconds"] == 0


def test_empty_risk_profile():
    cfg = RiskRuleConfig(
        rule_id="r1",
        rule_name="Empty Test",
        is_enabled=True,
        max_daily_loss=Decimal("2000"),
        max_trades_per_day=10,
        max_trades_per_hour=4,
        max_consecutive_losses=3,
        cooldown_minutes=30,
        max_position_value=None,
        max_position_qty=None,
        max_total_exposure=None,
        manual_pause_active=False,
    )
    res = evaluate_risk_profile([], cfg)
    assert res["overall_status"] == "SAFE"
    assert res["daily_loss"]["remaining_loss_allowance"] == 2000.0
