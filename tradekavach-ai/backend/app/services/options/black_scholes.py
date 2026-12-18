import math
from app.services.options.options_validation import ValidatedOptionInputs

SQRT_2 = math.sqrt(2.0)
SQRT_2PI = math.sqrt(2.0 * math.pi)


def norm_cdf(x: float) -> float:
    """Cumulative distribution function for standard normal distribution."""
    return 0.5 * (1.0 + math.erf(x / SQRT_2))


def norm_pdf(x: float) -> float:
    """Probability density function for standard normal distribution."""
    return math.exp(-0.5 * x * x) / SQRT_2PI


def intrinsic_value(spot: float, strike: float, option_type: str) -> float:
    """Return European option intrinsic payoff at expiry."""
    if option_type == "CALL":
        return max(0.0, spot - strike)
    return max(0.0, strike - spot)


def black_scholes_d1_d2(inp: ValidatedOptionInputs) -> tuple[float, float]:
    """Compute d1 and d2 for European Black-Scholes-Merton model."""
    sqrt_t = math.sqrt(inp.time_to_expiry_years)
    vol_sqrt_t = inp.volatility * sqrt_t
    d1 = (
        math.log(inp.spot / inp.strike)
        + (inp.risk_free_rate - inp.dividend_yield + 0.5 * inp.volatility * inp.volatility)
        * inp.time_to_expiry_years
    ) / vol_sqrt_t
    d2 = d1 - vol_sqrt_t
    return d1, d2


def black_scholes_price(inp: ValidatedOptionInputs) -> dict:
    """Price a European Call or Put option using the Black-Scholes-Merton formula.

    Returns theoretical fair value, intrinsic value, extrinsic time value, and assumptions.
    """
    intrinsic = intrinsic_value(inp.spot, inp.strike, inp.option_type)

    if inp.is_at_expiry:
        return {
            "theoretical_price": round(intrinsic, 4),
            "intrinsic_value": round(intrinsic, 4),
            "time_value": 0.0,
            "at_expiry_edge_case": True,
            "model": "BLACK_SCHOLES_MERTON_EUROPEAN",
        }

    d1, d2 = black_scholes_d1_d2(inp)
    disc_q = math.exp(-inp.dividend_yield * inp.time_to_expiry_years)
    disc_r = math.exp(-inp.risk_free_rate * inp.time_to_expiry_years)

    if inp.option_type == "CALL":
        price = inp.spot * disc_q * norm_cdf(d1) - inp.strike * disc_r * norm_cdf(d2)
    else:
        price = inp.strike * disc_r * norm_cdf(-d2) - inp.spot * disc_q * norm_cdf(-d1)

    price = max(0.0, price)
    time_value = max(0.0, price - intrinsic)

    return {
        "theoretical_price": round(price, 4),
        "intrinsic_value": round(intrinsic, 4),
        "time_value": round(time_value, 4),
        "at_expiry_edge_case": False,
        "model": "BLACK_SCHOLES_MERTON_EUROPEAN",
    }
