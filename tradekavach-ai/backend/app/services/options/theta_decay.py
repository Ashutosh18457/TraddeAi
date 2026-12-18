from typing import List, Optional

from app.services.options.greeks import calculate_greeks
from app.services.options.options_validation import validate_option_inputs


def analyze_theta_decay(
    spot: float,
    strike: float,
    option_type: str,
    days_to_expiry: float,
    volatility: float,
    risk_free_rate: float = 0.07,
    dividend_yield: float = 0.0,
    comparison_expiries_days: Optional[List[float]] = None,
) -> dict:
    """Model theoretical time-value decay across remaining days to expiry."""
    base_inp = validate_option_inputs(
        spot=spot,
        strike=strike,
        option_type=option_type,
        volatility=volatility,
        risk_free_rate=risk_free_rate,
        dividend_yield=dividend_yield,
        days_to_expiry=days_to_expiry,
    )
    current = calculate_greeks(base_inp)

    # Generate clean decay schedule from current DTE down to 0
    steps = max(4, min(20, int(max(1, days_to_expiry)) + 1))
    decay_curve = []
    if days_to_expiry <= 0:
        decay_curve.append(
            {
                "days_remaining": 0.0,
                "theoretical_price": current["theoretical_price"],
                "time_value": current["time_value"],
                "theta_per_day": current["greeks"]["theta_per_day"],
            }
        )
    else:
        for i in range(steps):
            d_rem = round(days_to_expiry * (1.0 - i / (steps - 1)), 2)
            step_inp = validate_option_inputs(
                spot=spot,
                strike=strike,
                option_type=option_type,
                volatility=volatility,
                risk_free_rate=risk_free_rate,
                dividend_yield=dividend_yield,
                days_to_expiry=max(0.0, d_rem),
            )
            g = calculate_greeks(step_inp)
            decay_curve.append(
                {
                    "days_remaining": d_rem,
                    "theoretical_price": g["theoretical_price"],
                    "time_value": g["time_value"],
                    "theta_per_day": g["greeks"]["theta_per_day"],
                }
            )

    # Expiry-day sensitivity snapshots (e.g., 1 day, 4 hours, 0 days)
    expiry_sensitivity = []
    for d_probe, label in [(1.0, "1 Day Left"), (0.25, "6 Hours Left"), (0.04, "1 Hour Left"), (0.0, "At Expiry")]:
        if d_probe <= max(1.0, days_to_expiry):
            p_inp = validate_option_inputs(
                spot=spot,
                strike=strike,
                option_type=option_type,
                volatility=volatility,
                risk_free_rate=risk_free_rate,
                dividend_yield=dividend_yield,
                days_to_expiry=d_probe,
            )
            g = calculate_greeks(p_inp)
            expiry_sensitivity.append(
                {
                    "label": label,
                    "days_remaining": d_probe,
                    "theoretical_price": g["theoretical_price"],
                    "time_value": g["time_value"],
                    "theta_per_day": g["greeks"]["theta_per_day"],
                }
            )

    # Comparison across different expiry dates
    compare_list = comparison_expiries_days or [max(1.0, days_to_expiry), 7.0, 14.0, 30.0]
    expiry_comparison = []
    seen = set()
    for d in compare_list:
        if d < 0 or d in seen:
            continue
        seen.add(d)
        c_inp = validate_option_inputs(
            spot=spot,
            strike=strike,
            option_type=option_type,
            volatility=volatility,
            risk_free_rate=risk_free_rate,
            dividend_yield=dividend_yield,
            days_to_expiry=d,
        )
        g = calculate_greeks(c_inp)
        expiry_comparison.append(
            {
                "days_to_expiry": d,
                "theoretical_price": g["theoretical_price"],
                "time_value": g["time_value"],
                "theta_per_day": g["greeks"]["theta_per_day"],
            }
        )

    return {
        "data_label": "HYPOTHETICAL_CONSTANT_SPOT_IV_DECAY",
        "current_price": current["theoretical_price"],
        "current_time_value": current["time_value"],
        "current_theta_per_day": current["greeks"]["theta_per_day"],
        "decay_curve": decay_curve,
        "expiry_day_sensitivity": expiry_sensitivity,
        "expiry_comparison": sorted(expiry_comparison, key=lambda x: x["days_to_expiry"]),
        "disclosure": (
            "Theta is non-linear and accelerates near expiry for at-the-money options. "
            "This simulation holds spot price and implied volatility constant; real option prices change dynamically with spot and IV."
        ),
    }
