import math
from typing import List, Optional

from app.services.options.black_scholes import black_scholes_price
from app.services.options.greeks import calculate_greeks
from app.services.options.options_validation import OptionsValidationError, validate_option_inputs


def solve_implied_volatility(
    market_price: float,
    spot: float,
    strike: float,
    option_type: str,
    days_to_expiry: float,
    risk_free_rate: float = 0.07,
    dividend_yield: float = 0.0,
    tol: float = 1e-6,
    max_iter: int = 100,
) -> dict:
    """Solve annualized implied volatility from market option price using Newton-Raphson + bisection fallback."""
    if market_price <= 0:
        raise OptionsValidationError("Observed option market price must be greater than zero.")

    base = validate_option_inputs(
        spot=spot,
        strike=strike,
        option_type=option_type,
        volatility=0.20,
        risk_free_rate=risk_free_rate,
        dividend_yield=dividend_yield,
        days_to_expiry=days_to_expiry,
    )
    if base.is_at_expiry:
        raise OptionsValidationError("Cannot solve implied volatility when time to expiry is zero.")

    t = base.time_to_expiry_years
    disc_q = math.exp(-base.dividend_yield * t)
    disc_r = math.exp(-base.risk_free_rate * t)

    if base.option_type == "CALL":
        lower_bound = max(0.0, base.spot * disc_q - base.strike * disc_r)
        upper_bound = base.spot * disc_q
    else:
        lower_bound = max(0.0, base.strike * disc_r - base.spot * disc_q)
        upper_bound = base.strike * disc_r

    if market_price <= lower_bound + 1e-9 or market_price >= upper_bound - 1e-9:
        raise OptionsValidationError(
            f"Market price ({market_price}) lies outside European no-arbitrage bounds "
            f"[{round(lower_bound, 4)}, {round(upper_bound, 4)}]."
        )

    def _f_and_vega(vol: float) -> tuple[float, float]:
        inp = validate_option_inputs(
            spot=spot,
            strike=strike,
            option_type=option_type,
            volatility=vol,
            risk_free_rate=risk_free_rate,
            dividend_yield=dividend_yield,
            days_to_expiry=days_to_expiry,
        )
        g = calculate_greeks(inp)
        price = g["theoretical_price"]
        vega_unit = g["greeks"]["vega_per_1pct"] * 100.0
        return price - market_price, vega_unit

    low, high = 1e-5, 5.0
    sigma = 0.25
    method_used = "NEWTON_RAPHSON"
    converged = False

    for i in range(max_iter):
        diff, vega = _f_and_vega(sigma)
        if abs(diff) < tol:
            converged = True
            break

        if diff < 0:
            low = max(low, sigma)
        else:
            high = min(high, sigma)

        if vega > 1e-6:
            cand = sigma - diff / vega
            if low < cand < high:
                sigma = cand
            else:
                method_used = "BISECTION_HYBRID"
                sigma = 0.5 * (low + high)
        else:
            method_used = "BISECTION_HYBRID"
            sigma = 0.5 * (low + high)

        if abs(high - low) < tol:
            converged = True
            break

    if not converged:
        # Final bisection polish
        method_used = "BISECTION_FALLBACK"
        for _ in range(80):
            mid = 0.5 * (low + high)
            diff, _ = _f_and_vega(mid)
            if abs(diff) < tol or abs(high - low) < tol:
                sigma = mid
                converged = True
                break
            if diff < 0:
                low = mid
            else:
                high = mid
            sigma = mid

    if not converged:
        raise OptionsValidationError("Implied volatility solver did not converge for the provided inputs.")

    final_inp = validate_option_inputs(
        spot=spot,
        strike=strike,
        option_type=option_type,
        volatility=sigma,
        risk_free_rate=risk_free_rate,
        dividend_yield=dividend_yield,
        days_to_expiry=days_to_expiry,
    )
    priced = black_scholes_price(final_inp)

    return {
        "implied_volatility": round(sigma, 6),
        "implied_volatility_pct": round(sigma * 100.0, 2),
        "model_price_check": priced["theoretical_price"],
        "market_price_input": round(market_price, 4),
        "solver_method": method_used,
        "converged": True,
    }


def analyze_iv_context(
    market_price: float,
    spot: float,
    strike: float,
    option_type: str,
    days_to_expiry: float,
    risk_free_rate: float = 0.07,
    dividend_yield: float = 0.0,
    strike_quotes: Optional[List[dict]] = None,
    expiry_quotes: Optional[List[dict]] = None,
    historical_ivs: Optional[List[float]] = None,
) -> dict:
    """Solve IV and compute strike/expiry comparisons, IV scenarios, and genuine-data-only IV Rank/Percentile."""
    solved = solve_implied_volatility(
        market_price=market_price,
        spot=spot,
        strike=strike,
        option_type=option_type,
        days_to_expiry=days_to_expiry,
        risk_free_rate=risk_free_rate,
        dividend_yield=dividend_yield,
    )
    base_iv = solved["implied_volatility"]

    strike_comparison = []
    if strike_quotes:
        for q in strike_quotes:
            try:
                res = solve_implied_volatility(
                    market_price=float(q["market_price"]),
                    spot=spot,
                    strike=float(q["strike"]),
                    option_type=q.get("option_type", option_type),
                    days_to_expiry=days_to_expiry,
                    risk_free_rate=risk_free_rate,
                    dividend_yield=dividend_yield,
                )
                strike_comparison.append({"strike": float(q["strike"]), "iv_pct": res["implied_volatility_pct"]})
            except OptionsValidationError as exc:
                strike_comparison.append({"strike": float(q["strike"]), "error": str(exc)})

    expiry_comparison = []
    if expiry_quotes:
        for q in expiry_quotes:
            try:
                res = solve_implied_volatility(
                    market_price=float(q["market_price"]),
                    spot=spot,
                    strike=strike,
                    option_type=option_type,
                    days_to_expiry=float(q["days_to_expiry"]),
                    risk_free_rate=risk_free_rate,
                    dividend_yield=dividend_yield,
                )
                expiry_comparison.append({"days_to_expiry": float(q["days_to_expiry"]), "iv_pct": res["implied_volatility_pct"]})
            except OptionsValidationError as exc:
                expiry_comparison.append({"days_to_expiry": float(q["days_to_expiry"]), "error": str(exc)})

    iv_scenarios = []
    for shock_pct in (-5.0, -2.0, 0.0, 2.0, 5.0):
        shocked_iv = max(0.01, min(5.0, base_iv + (shock_pct / 100.0)))
        inp = validate_option_inputs(
            spot=spot,
            strike=strike,
            option_type=option_type,
            volatility=shocked_iv,
            risk_free_rate=risk_free_rate,
            dividend_yield=dividend_yield,
            days_to_expiry=days_to_expiry,
        )
        p = black_scholes_price(inp)
        iv_scenarios.append(
            {
                "label": f"IV {'+' if shock_pct > 0 else ''}{shock_pct}%",
                "iv_pct": round(shocked_iv * 100.0, 2),
                "theoretical_price": p["theoretical_price"],
            }
        )

    # Strict rule: compute IV Rank / Percentile ONLY when genuine historical records >= 5 exist
    iv_rank_info = {
        "available": False,
        "historical_samples": len(historical_ivs or []),
        "iv_rank": None,
        "iv_percentile": None,
        "note": "Historical IV Rank/Percentile requires at least 5 genuine stored IV observations. No fabricated data used.",
    }
    if historical_ivs and len(historical_ivs) >= 5:
        lo = min(historical_ivs)
        hi = max(historical_ivs)
        iv_rank = round(((base_iv - lo) / (hi - lo)) * 100.0, 2) if hi > lo else 50.0
        below_count = sum(1 for v in historical_ivs if v <= base_iv)
        iv_percentile = round((below_count / len(historical_ivs)) * 100.0, 2)
        iv_rank_info = {
            "available": True,
            "historical_samples": len(historical_ivs),
            "iv_rank": iv_rank,
            "iv_percentile": iv_percentile,
            "note": "Computed strictly from stored user/market IV snapshots.",
        }

    return {
        **solved,
        "strike_comparison": strike_comparison,
        "expiry_comparison": expiry_comparison,
        "iv_scenarios": iv_scenarios,
        "historical_iv_metrics": iv_rank_info,
    }
