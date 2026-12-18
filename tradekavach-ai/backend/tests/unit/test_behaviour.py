from datetime import date, datetime
from decimal import Decimal

from app.services.behaviour import TradeRecord
from app.services.behaviour.insights_engine import run_full_behaviour_analysis
from app.services.behaviour.overtrading import analyze_overtrading
from app.services.behaviour.position_sizing import analyze_position_sizing
from app.services.behaviour.revenge_patterns import analyze_revenge_patterns
from app.services.behaviour.scoring import compute_discipline_score
from app.services.behaviour.time_analysis import analyze_time_performance
from app.services.behaviour.win_loss_analysis import analyze_win_loss


def _synthetic_trade(
    idx: int,
    symbol: str,
    day: date,
    entry_hm: tuple[int, int],
    exit_hm: tuple[int, int],
    turnover: str,
    net_pnl: str,
) -> TradeRecord:
    entry_dt = datetime(day.year, day.month, day.day, entry_hm[0], entry_hm[1])
    exit_dt = datetime(day.year, day.month, day.day, exit_hm[0], exit_hm[1])
    net = Decimal(net_pnl)
    charges = Decimal("50.00")
    return TradeRecord(
        id=f"test-trade-{idx}",
        symbol=symbol,
        segment="FNO_OPT",
        broker_name="groww",
        quantity=Decimal("75"),
        turnover=Decimal(turnover),
        gross_pnl=net + charges,
        total_charges=charges,
        net_pnl=net,
        entry_time=entry_dt,
        exit_time=exit_dt,
        trade_date=day,
        holding_minutes=max(1, int((exit_dt - entry_dt).total_seconds() // 60)),
    )


def test_overtrading_detection():
    d1 = date(2026, 12, 15)
    d2 = date(2026, 12, 16)
    trades = [
        _synthetic_trade(1, "NIFTYCE", d1, (9, 20), (9, 30), "10000", "500"),
        _synthetic_trade(2, "NIFTYPE", d1, (10, 0), (10, 15), "10000", "400"),
        _synthetic_trade(3, "NIFTYCE", d2, (9, 20), (9, 25), "10000", "-200"),
        _synthetic_trade(4, "NIFTYCE", d2, (9, 30), (9, 35), "10000", "-200"),
        _synthetic_trade(5, "NIFTYCE", d2, (9, 40), (9, 45), "10000", "-200"),
        _synthetic_trade(6, "NIFTYCE", d2, (9, 50), (9, 55), "10000", "-200"),
    ]
    res = analyze_overtrading(trades, max_trades_per_day_rule=3)
    assert res["status"] == "OK"
    assert res["active_days"] == 2
    assert len(res["overtrading_days"]) == 1
    assert res["overtrading_days"][0]["date"] == "2026-12-16"


def test_revenge_pattern_and_sizing_escalation():
    d = date(2026, 12, 18)
    trades = [
        _synthetic_trade(1, "NIFTYCE", d, (9, 20), (9, 40), "10000", "600"),
        _synthetic_trade(2, "NIFTYCE", d, (10, 30), (10, 45), "10000", "-800"),
        # Entered 4 minutes after loss with 2x turnover -> Possible revenge-trading pattern
        _synthetic_trade(3, "NIFTYCE", d, (10, 49), (11, 2), "20000", "-1200"),
        # Entered 3 minutes after consecutive loss with oversized spike (>2x median)
        _synthetic_trade(4, "NIFTYPE", d, (11, 5), (11, 15), "35000", "-500"),
    ]
    rev = analyze_revenge_patterns(trades, cooldown_minutes=15)
    assert rev["flagged_events_count"] >= 2
    assert any("revenge-trading" in ev["label"].lower() for ev in rev["events"])

    sz = analyze_position_sizing(trades)
    assert sz["max_position_value"] == 17500.0
    assert sz["avg_size_after_loss"] > sz["avg_size_after_win"]
    assert len(sz["unusual_spikes"]) >= 1


def test_win_loss_and_consecutive_losses():
    d = date(2026, 12, 18)
    trades = [
        _synthetic_trade(1, "SBIN", d, (9, 20), (9, 30), "10000", "1000"),
        _synthetic_trade(2, "SBIN", d, (9, 40), (9, 50), "10000", "-300"),
        _synthetic_trade(3, "SBIN", d, (10, 0), (10, 10), "10000", "-400"),
        _synthetic_trade(4, "SBIN", d, (10, 20), (10, 30), "10000", "-200"),
        _synthetic_trade(5, "SBIN", d, (11, 0), (11, 20), "10000", "800"),
    ]
    wl = analyze_win_loss(trades)
    assert wl["winning_trades"] == 2
    assert wl["losing_trades"] == 3
    assert wl["win_rate"] == 40.0
    assert wl["max_consecutive_losses"] == 3
    assert wl["max_consecutive_wins"] == 1
    assert wl["profit_factor"] == 2.0


def test_time_analysis_sessions():
    d = date(2026, 12, 18)
    trades = [
        _synthetic_trade(1, "INFY", d, (9, 30), (10, 0), "10000", "900"),
        _synthetic_trade(2, "INFY", d, (14, 15), (14, 40), "10000", "-600"),
    ]
    tp = analyze_time_performance(trades)
    assert len(tp["sessions"]) == 2
    assert tp["sessions"][0]["bucket"].startswith("Morning Open")
    assert tp["sessions"][0]["net_pnl"] == 900.0
    assert tp["sessions"][1]["bucket"].startswith("Closing Session")
    assert tp["sessions"][1]["net_pnl"] == -600.0


def test_empty_and_small_sample_discipline_score():
    empty_res = run_full_behaviour_analysis([])
    assert empty_res["total_trades_analyzed"] == 0
    assert empty_res["discipline_score"]["score"] is None
    assert empty_res["discipline_score"]["confidence"] == "INSUFFICIENT"

    d = date(2026, 12, 18)
    three_trades = [
        _synthetic_trade(1, "TCS", d, (9, 20), (9, 40), "10000", "400"),
        _synthetic_trade(2, "TCS", d, (10, 0), (10, 20), "10000", "300"),
        _synthetic_trade(3, "TCS", d, (11, 0), (11, 20), "10000", "-150"),
    ]
    small_res = run_full_behaviour_analysis(three_trades)
    assert small_res["discipline_score"]["score"] is None
    assert small_res["discipline_score"]["confidence"] == "INSUFFICIENT"

    # 6 trades unlocks score
    six_trades = three_trades + [
        _synthetic_trade(4, "TCS", d, (11, 50), (12, 10), "10000", "250"),
        _synthetic_trade(5, "TCS", d, (12, 40), (13, 0), "10000", "200"),
        _synthetic_trade(6, "TCS", d, (13, 30), (13, 50), "10000", "150"),
    ]
    full_res = run_full_behaviour_analysis(six_trades, journal_count=4)
    assert full_res["discipline_score"]["score"] is not None
    assert 0 <= full_res["discipline_score"]["score"] <= 100
    assert full_res["ai_explanations"]["source"] == "DETERMINISTIC_ENGINE"
