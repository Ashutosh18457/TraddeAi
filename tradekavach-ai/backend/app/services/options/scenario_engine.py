from typing import List, Optional

from app.services.options.greeks import calculate_greeks
from app.services.options.options_validation import validate_option_inputs


def run_what_if_scenarios(
    spot: float,
    strike: float,
    option_type: str,
    days_to_expiry: float,
    volatility: float,
    risk_free_rate: float = 0.07,
    dividend_yield: float = 0.0,
    custom_spot_shift_pct: Optional[float] = None,
    custom_iv_shift_pct: Optional[float] = None,
    custom_days_elapsed: Optional[float] = None,
    custom_rate_shift_pct: Optional[float] = None,
) -> dict:
    """Evaluate hypothetical spot, IV, time-decay, and rate scenarios under Black-Scholes-Merton."""
    base_inp = validate_option_inputs(
        spot=spot,
        strike=strike,
        option_type=option_type,
        volatility=volatility,
        risk_free_rate=risk_free_rate,
        dividend_yield=dividend_yield,
        days_to_expiry=days_to_expiry,
    )
    base_res = calculate_greeks(base_inp)
    base_price = base_res["theoretical_price"]

    presets = [
        ("Base Case", 0.0, 0.0, 0.0, 0.0),
        ("Bullish (+5% Spot)", 0.05, 0.0, 0.0, 0.0),
        ("Bearish (-5% Spot)", -0.05, 0.0, 0.0, 0.0),
        ("Sideways (0% Spot, -1d Time)", 0.0, 0.0, min(1.0, days_to_expiry), 0.0),
        ("IV Increase (+5% Vol)", 0.0, 0.05, 0.0, 0.0),
        ("IV Decrease (-5% Vol)", 0.0, -0.05, 0.0, 0.0),
        ("Time Decay (Half DTE Remaining)", 0.0, 0.0, days_to_expiry * 0.5, 0.0),
    ]

    if any(x is not None for x in (custom_spot_shift_pct, custom_iv_shift_pct, custom_days_elapsed, custom_rate_shift_pct)):
        presets.append(
            (
                "Custom Hypothetical Scenario",
                (custom_spot_shift_pct or 0.0) / 100.0,
                (custom_iv_shift_pct or 0.0) / 100.0,
                max(0.0, custom_days_elapsed or 0.0),
                (custom_rate_shift_pct or 0.0) / 100.0,
            )
        )

    scenarios: List[dict] = []
    for name, s_shift, iv_shift, d_elapsed, r_shift in presets:
        s_new = max(0.01, spot * (1.0 + s_shift))
        iv_new = max(0.01, min(5.0, volatility + iv_shift))
        d_new = max(0.0, days_to_expiry - d_elapsed)
        r_new = max(-0.05, min(0.50, risk_free_rate + r_shift))

        inp = validate_option_inputs(
            spot=s_new,
            strike=strike,
            option_type=option_type,
            volatility=iv_new,
            risk_free_rate=r_new,
            dividend_yield=dividend_yield,
            days_to_expiry=d_new,
        )
        res = calculate_greeks(inp)
        pnl_change = round(res["theoretical_price"] - base_price, 4)

        scenarios.append(
            {
                "scenario_name": name,
                "label": "HYPOTHETICAL_SIMULATION",
                "spot": round(s_new, 2),
                "volatility_pct": round(iv_new * 100.0, 2),
                "days_to_expiry": round(d_new, 2),
                "risk_free_rate_pct": round(r_new * 100.0, 2),
                "theoretical_price": res["theoretical_price"],
                "estimated_pnl_change": pnl_change,
                "greeks": res["greeks"],
            }
        )

    return {
        "data_label": "HYPOTHETICAL_SIMULATION",
        "base_price": base_price,
        "scenarios": scenarios,
        "disclosure": "All scenarios are strictly hypothetical mathematical simulations, not market predictions or trade recommendations.",
    }
