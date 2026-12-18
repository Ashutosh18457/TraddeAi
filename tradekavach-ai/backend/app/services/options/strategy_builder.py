from decimal import Decimal
from typing import Dict, List

from app.services.options.black_scholes import black_scholes_price
from app.services.options.options_validation import OptionsValidationError, validate_option_inputs
from app.services.options.payoff_engine import OptionLeg, simulate_payoff

STRATEGY_CATALOG: Dict[str, dict] = {
    "BULL_CALL_SPREAD": {
        "code": "BULL_CALL_SPREAD",
        "name": "Bull Call Spread",
        "outlook": "Moderately Bullish",
        "risk_explanation": "Defined max profit and defined max loss (limited to net debit paid). Lower cost than naked long call, with capped upside.",
    },
    "BEAR_PUT_SPREAD": {
        "code": "BEAR_PUT_SPREAD",
        "name": "Bear Put Spread",
        "outlook": "Moderately Bearish",
        "risk_explanation": "Defined max profit and defined max loss (limited to net debit paid). Reduces cost via short lower-strike put, capping downside gain.",
    },
    "BULL_PUT_SPREAD": {
        "code": "BULL_PUT_SPREAD",
        "name": "Bull Put Spread",
        "outlook": "Neutral to Bullish",
        "risk_explanation": "Net credit strategy with defined risk. Max profit is net credit; max loss equals strike width minus net credit.",
    },
    "BEAR_CALL_SPREAD": {
        "code": "BEAR_CALL_SPREAD",
        "name": "Bear Call Spread",
        "outlook": "Neutral to Bearish",
        "risk_explanation": "Net credit strategy with defined risk. Max profit is net credit; max loss equals strike width minus net credit.",
    },
    "LONG_STRADDLE": {
        "code": "LONG_STRADDLE",
        "name": "Long Straddle",
        "outlook": "High Volatility / Large Move Either Side",
        "risk_explanation": "Max loss is total debit paid if spot settles near strike at expiry; suffers rapid time decay if volatility falls or spot stays flat.",
    },
    "LONG_STRANGLE": {
        "code": "LONG_STRANGLE",
        "name": "Long Strangle",
        "outlook": "Large Move Either Side",
        "risk_explanation": "Cheaper than a straddle using OTM strikes, but requires a larger underlying move to reach either breakeven.",
    },
    "IRON_CONDOR": {
        "code": "IRON_CONDOR",
        "name": "Iron Condor",
        "outlook": "Range-Bound / Low Volatility",
        "risk_explanation": "Defined-risk net credit strategy combining a Bull Put Spread and Bear Call Spread. Losses occur if spot breaks past outer wing breakevens.",
    },
}


def _bs_premium(spot: float, strike: float, opt_type: str, days: float, vol: float, r: float, q: float) -> Decimal:
    inp = validate_option_inputs(
        spot=spot,
        strike=strike,
        option_type=opt_type,
        volatility=vol,
        risk_free_rate=r,
        dividend_yield=q,
        days_to_expiry=max(0.01, days),
    )
    return Decimal(str(round(black_scholes_price(inp)["theoretical_price"], 2)))


def build_and_simulate_strategy(
    strategy_code: str,
    spot: float,
    step_width: float = 100.0,
    quantity: float = 75.0,
    days_to_expiry: float = 7.0,
    volatility: float = 0.18,
    risk_free_rate: float = 0.07,
    dividend_yield: float = 0.0,
    custom_legs: List[dict] | None = None,
) -> dict:
    """Build legs (or evaluate user-supplied premiums/strikes) for educational strategy analysis."""
    code = strategy_code.strip().upper()
    if code not in STRATEGY_CATALOG:
        raise OptionsValidationError(f"Unsupported strategy '{strategy_code}'.")
    if step_width <= 0 or quantity <= 0:
        raise OptionsValidationError("step_width and quantity must be positive.")

    atm = round(spot / step_width) * step_width
    qty_dec = Decimal(str(quantity))
    legs: List[OptionLeg] = []

    if custom_legs:
        for cl in custom_legs:
            legs.append(
                OptionLeg(
                    option_type=cl["option_type"].upper(),
                    side=cl["side"].upper(),
                    strike=Decimal(str(cl["strike"])),
                    premium=Decimal(str(cl["premium"])),
                    quantity=Decimal(str(cl.get("quantity", quantity))),
                )
            )
    else:
        specs = _template_leg_specs(code, atm, step_width)
        for opt_type, side, strike in specs:
            prem = _bs_premium(spot, strike, opt_type, days_to_expiry, volatility, risk_free_rate, dividend_yield)
            legs.append(
                OptionLeg(
                    option_type=opt_type,
                    side=side,
                    strike=Decimal(str(strike)),
                    premium=prem,
                    quantity=qty_dec,
                )
            )

    sim = simulate_payoff(
        legs=legs,
        current_spot=spot,
        days_to_expiry=days_to_expiry,
        volatility=volatility,
        risk_free_rate=risk_free_rate,
        dividend_yield=dividend_yield,
    )

    return {
        "strategy": STRATEGY_CATALOG[code],
        "premium_source": "USER_CUSTOM_LEGS" if custom_legs else "THEORETICAL_BLACK_SCHOLES_ESTIMATE",
        "legs": [
            {
                "option_type": l.option_type,
                "side": l.side,
                "strike": float(l.strike),
                "premium": float(l.premium),
                "quantity": float(l.quantity),
            }
            for l in legs
        ],
        **sim,
        "educational_note": "Educational strategy simulation only. Not a suitability recommendation or profit guarantee.",
    }


def _template_leg_specs(code: str, atm: float, w: float) -> list[tuple[str, str, float]]:
    if code == "BULL_CALL_SPREAD":
        return [("CALL", "BUY", atm), ("CALL", "SELL", atm + w)]
    if code == "BEAR_PUT_SPREAD":
        return [("PUT", "BUY", atm), ("PUT", "SELL", max(w, atm - w))]
    if code == "BULL_PUT_SPREAD":
        return [("PUT", "SELL", atm), ("PUT", "BUY", max(w, atm - w))]
    if code == "BEAR_CALL_SPREAD":
        return [("CALL", "SELL", atm), ("CALL", "BUY", atm + w)]
    if code == "LONG_STRADDLE":
        return [("CALL", "BUY", atm), ("PUT", "BUY", atm)]
    if code == "LONG_STRANGLE":
        return [("CALL", "BUY", atm + w), ("PUT", "BUY", max(w, atm - w))]
    # IRON_CONDOR
    return [
        ("PUT", "BUY", max(w, atm - 2 * w)),
        ("PUT", "SELL", max(w, atm - w)),
        ("CALL", "SELL", atm + w),
        ("CALL", "BUY", atm + 2 * w),
    ]
