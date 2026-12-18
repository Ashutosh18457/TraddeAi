import math
from app.services.options.black_scholes import black_scholes_d1_d2, black_scholes_price, norm_cdf, norm_pdf
from app.services.options.options_validation import ValidatedOptionInputs

MODEL_ASSUMPTIONS = [
    "European-style exercise only (no early exercise adjustment).",
    "Assumes constant volatility and risk-free rate over the remaining life of the option.",
    "Assumes frictionless markets (no transaction taxes, slippage, or discrete jump risk).",
    "Outputs are theoretical Black-Scholes-Merton values, NOT live exchange market Greeks.",
]


def calculate_greeks(inp: ValidatedOptionInputs) -> dict:
    """Calculate theoretical European Black-Scholes-Merton option price and Greeks."""
    pricing = black_scholes_price(inp)

    if inp.is_at_expiry:
        if inp.option_type == "CALL":
            delta = 1.0 if inp.spot > inp.strike else (0.5 if inp.spot == inp.strike else 0.0)
        else:
            delta = -1.0 if inp.spot < inp.strike else (-0.5 if inp.spot == inp.strike else 0.0)

        return {
            **pricing,
            "data_label": "THEORETICAL_AT_EXPIRY_INTRINSIC",
            "greeks": {
                "delta": round(delta, 6),
                "gamma": 0.0,
                "theta_annual": 0.0,
                "theta_per_day": 0.0,
                "vega_per_1pct": 0.0,
                "rho_per_1pct": 0.0,
            },
            "assumptions": MODEL_ASSUMPTIONS,
        }

    t = inp.time_to_expiry_years
    sqrt_t = math.sqrt(t)
    d1, d2 = black_scholes_d1_d2(inp)
    disc_q = math.exp(-inp.dividend_yield * t)
    disc_r = math.exp(-inp.risk_free_rate * t)
    pdf_d1 = norm_pdf(d1)

    if inp.option_type == "CALL":
        delta = disc_q * norm_cdf(d1)
        theta_annual = (
            -(inp.spot * disc_q * pdf_d1 * inp.volatility) / (2.0 * sqrt_t)
            - inp.risk_free_rate * inp.strike * disc_r * norm_cdf(d2)
            + inp.dividend_yield * inp.spot * disc_q * norm_cdf(d1)
        )
        rho_per_1pct = (inp.strike * t * disc_r * norm_cdf(d2)) / 100.0
    else:
        delta = disc_q * (norm_cdf(d1) - 1.0)
        theta_annual = (
            -(inp.spot * disc_q * pdf_d1 * inp.volatility) / (2.0 * sqrt_t)
            + inp.risk_free_rate * inp.strike * disc_r * norm_cdf(-d2)
            - inp.dividend_yield * inp.spot * disc_q * norm_cdf(-d1)
        )
        rho_per_1pct = (-inp.strike * t * disc_r * norm_cdf(-d2)) / 100.0

    gamma = (disc_q * pdf_d1) / (inp.spot * inp.volatility * sqrt_t)
    vega_per_1pct = (inp.spot * disc_q * pdf_d1 * sqrt_t) / 100.0
    theta_per_day = theta_annual / 365.0

    return {
        **pricing,
        "data_label": "THEORETICAL_BLACK_SCHOLES",
        "greeks": {
            "delta": round(delta, 6),
            "gamma": round(gamma, 6),
            "theta_annual": round(theta_annual, 4),
            "theta_per_day": round(theta_per_day, 4),
            "vega_per_1pct": round(vega_per_1pct, 4),
            "rho_per_1pct": round(rho_per_1pct, 4),
        },
        "assumptions": MODEL_ASSUMPTIONS,
    }
