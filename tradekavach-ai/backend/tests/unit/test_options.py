import math
from decimal import Decimal
import pytest

from app.services.options.black_scholes import black_scholes_price
from app.services.options.greeks import calculate_greeks
from app.services.options.implied_volatility import analyze_iv_context, solve_implied_volatility
from app.services.options.options_validation import OptionsValidationError, validate_option_inputs
from app.services.options.payoff_engine import OptionLeg, simulate_payoff
from app.services.options.scenario_engine import run_what_if_scenarios
from app.services.options.strategy_builder import build_and_simulate_strategy
from app.services.options.theta_decay import analyze_theta_decay


def test_black_scholes_reference_call_put_and_parity():
    # Classic benchmark: S=100, K=100, T=1.0 (365 days), r=5%, sigma=20%, q=0
    call_inp = validate_option_inputs(100, 100, "CALL", volatility=0.20, risk_free_rate=0.05, days_to_expiry=365)
    put_inp = validate_option_inputs(100, 100, "PUT", volatility=0.20, risk_free_rate=0.05, days_to_expiry=365)

    c = black_scholes_price(call_inp)
    p = black_scholes_price(put_inp)

    assert abs(c["theoretical_price"] - 10.4506) < 0.01
    assert abs(p["theoretical_price"] - 5.5735) < 0.01

    # Put-Call Parity: C - P = S - K * e^(-rT)
    rhs = 100.0 - 100.0 * math.exp(-0.05 * 1.0)
    assert abs((c["theoretical_price"] - p["theoretical_price"]) - rhs) < 0.01


def test_greeks_reference_values_and_expiry_edge_case():
    call_inp = validate_option_inputs(100, 100, "CALL", volatility=0.20, risk_free_rate=0.05, days_to_expiry=365)
    put_inp = validate_option_inputs(100, 100, "PUT", volatility=0.20, risk_free_rate=0.05, days_to_expiry=365)

    gc = calculate_greeks(call_inp)
    gp = calculate_greeks(put_inp)

    assert abs(gc["greeks"]["delta"] - 0.6368) < 0.002
    assert abs(gp["greeks"]["delta"] - (-0.3632)) < 0.002
    assert abs(gc["greeks"]["gamma"] - 0.01876) < 0.0005
    assert abs(gc["greeks"]["vega_per_1pct"] - 0.3752) < 0.005
    assert gc["greeks"]["theta_per_day"] < 0
    assert gc["data_label"] == "THEORETICAL_BLACK_SCHOLES"

    # Zero expiry edge case
    exp_inp = validate_option_inputs(115, 100, "CALL", volatility=0.20, risk_free_rate=0.05, days_to_expiry=0)
    exp_res = calculate_greeks(exp_inp)
    assert exp_res["at_expiry_edge_case"] is True
    assert exp_res["theoretical_price"] == 15.0
    assert exp_res["greeks"]["delta"] == 1.0
    assert exp_res["greeks"]["gamma"] == 0.0


def test_theta_decay_curve():
    res = analyze_theta_decay(spot=24500, strike=24500, option_type="CALL", days_to_expiry=10, volatility=0.16)
    curve = res["decay_curve"]
    assert len(curve) >= 4
    assert curve[0]["time_value"] > curve[-1]["time_value"]
    assert curve[-1]["time_value"] == 0.0


def test_implied_volatility_convergence_and_bounds():
    target_vol = 0.32
    inp = validate_option_inputs(24500, 24600, "CALL", volatility=target_vol, risk_free_rate=0.07, days_to_expiry=14)
    market_px = black_scholes_price(inp)["theoretical_price"]

    solved = solve_implied_volatility(
        market_price=market_px,
        spot=24500,
        strike=24600,
        option_type="CALL",
        days_to_expiry=14,
        risk_free_rate=0.07,
    )
    assert solved["converged"] is True
    assert abs(solved["implied_volatility"] - target_vol) < 1e-4

    # Arbitrage violation check (call priced below intrinsic value)
    with pytest.raises(OptionsValidationError):
        solve_implied_volatility(market_price=50.0, spot=24500, strike=24000, option_type="CALL", days_to_expiry=14)

    # Insufficient historical IV snapshots must NOT fabricate IV Rank
    ctx = analyze_iv_context(market_price=market_px, spot=24500, strike=24600, option_type="CALL", days_to_expiry=14, historical_ivs=[0.20, 0.25])
    assert ctx["historical_iv_metrics"]["available"] is False
    assert ctx["historical_iv_metrics"]["iv_rank"] is None


def test_invalid_inputs_rejected():
    with pytest.raises(OptionsValidationError):
        validate_option_inputs(-100, 100, "CALL", days_to_expiry=10)
    with pytest.raises(OptionsValidationError):
        validate_option_inputs(100, 0, "PUT", days_to_expiry=10)
    with pytest.raises(OptionsValidationError):
        validate_option_inputs(100, 100, "BINARY", days_to_expiry=10)
    with pytest.raises(OptionsValidationError):
        validate_option_inputs(100, 100, "CALL", days_to_expiry=-1)


def test_payoff_and_multileg_strategies():
    # Long Call: unlimited max profit, max loss = premium paid
    lc = simulate_payoff(
        legs=[OptionLeg("CALL", "BUY", Decimal("24500"), Decimal("120"), Decimal("75"))],
        current_spot=24500,
    )
    assert lc["max_profit"] == "UNLIMITED"
    assert lc["max_loss"] == 9000.0
    assert lc["breakeven_points"] == [24620.0]

    # Bull Call Spread with custom legs: Buy 24500C @ 150, Sell 24700C @ 60 (net debit 90 * 75 = 6750; max profit = 110 * 75 = 8250)
    bcs = build_and_simulate_strategy(
        strategy_code="BULL_CALL_SPREAD",
        spot=24500,
        quantity=75,
        custom_legs=[
            {"option_type": "CALL", "side": "BUY", "strike": 24500, "premium": 150, "quantity": 75},
            {"option_type": "CALL", "side": "SELL", "strike": 24700, "premium": 60, "quantity": 75},
        ],
    )
    assert bcs["max_loss"] == 6750.0
    assert bcs["max_profit"] == 8250.0
    assert bcs["breakeven_points"] == [24590.0]

    # Iron Condor generates 4 legs & defined max profit/loss
    ic = build_and_simulate_strategy(strategy_code="IRON_CONDOR", spot=24500, step_width=100, quantity=75, days_to_expiry=7, volatility=0.18)
    assert len(ic["legs"]) == 4
    assert isinstance(ic["max_profit"], float)
    assert isinstance(ic["max_loss"], float)
    assert len(ic["breakeven_points"]) == 2


def test_what_if_scenarios():
    res = run_what_if_scenarios(
        spot=24500,
        strike=24500,
        option_type="CALL",
        days_to_expiry=10,
        volatility=0.18,
        custom_spot_shift_pct=3.0,
        custom_iv_shift_pct=2.0,
        custom_days_elapsed=2.0,
    )
    assert res["data_label"] == "HYPOTHETICAL_SIMULATION"
    assert len(res["scenarios"]) == 8
    bullish = next(s for s in res["scenarios"] if s["scenario_name"].startswith("Bullish"))
    assert bullish["estimated_pnl_change"] > 0
