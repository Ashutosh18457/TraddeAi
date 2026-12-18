from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional

from app.services.options.black_scholes import black_scholes_price
from app.services.options.options_validation import OptionsValidationError, validate_option_inputs

TWO = Decimal("0.01")


def _r2(val: Decimal) -> float:
    return float(val.quantize(TWO, rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class OptionLeg:
    option_type: str  # CALL | PUT
    side: str         # BUY | SELL
    strike: Decimal
    premium: Decimal
    quantity: Decimal  # total units (e.g. lots * lot_size)


def _leg_expiry_pnl(leg: OptionLeg, spot_at_expiry: Decimal) -> Decimal:
    if leg.option_type == "CALL":
        intrinsic = max(Decimal("0"), spot_at_expiry - leg.strike)
    else:
        intrinsic = max(Decimal("0"), leg.strike - spot_at_expiry)

    if leg.side == "BUY":
        return (intrinsic - leg.premium) * leg.quantity
    return (leg.premium - intrinsic) * leg.quantity


def simulate_payoff(
    legs: List[OptionLeg],
    current_spot: float,
    days_to_expiry: float = 0.0,
    volatility: float = 0.20,
    risk_free_rate: float = 0.07,
    dividend_yield: float = 0.0,
    price_range_pct: float = 0.15,
) -> dict:
    """Compute exact Decimal expiry payoff, breakevens, max profit/loss, and current theoretical MTM curve."""
    if not legs:
        raise OptionsValidationError("At least one option leg is required.")
    if current_spot <= 0:
        raise OptionsValidationError("Current spot price must be positive.")

    for leg in legs:
        if leg.option_type not in ("CALL", "PUT"):
            raise OptionsValidationError("Each leg option_type must be CALL or PUT.")
        if leg.side not in ("BUY", "SELL"):
            raise OptionsValidationError("Each leg side must be BUY or SELL.")
        if leg.strike <= 0 or leg.quantity <= 0 or leg.premium < 0:
            raise OptionsValidationError("Strike and quantity must be > 0 and premium >= 0.")

    # Net premium: positive = net credit received, negative = net debit paid
    net_premium = sum(
        (leg.premium * leg.quantity if leg.side == "SELL" else -leg.premium * leg.quantity)
        for leg in legs
    )

    strikes = sorted({leg.strike for leg in legs})
    spot_dec = Decimal(str(current_spot))
    min_k = min(strikes + [spot_dec])
    max_k = max(strikes + [spot_dec])
    pad = max(spot_dec * Decimal(str(price_range_pct)), (max_k - min_k) * Decimal("0.5"), Decimal("50"))
    low_spot = max(Decimal("1"), (min_k - pad).quantize(TWO, rounding=ROUND_HALF_UP))
    high_spot = (max_k + pad).quantize(TWO, rounding=ROUND_HALF_UP)

    # Evaluate piecewise-linear expiry payoff at strikes, boundaries, and dense grid
    grid_points = 41
    step = (high_spot - low_spot) / Decimal(grid_points - 1)
    sample_spots = sorted({(low_spot + step * Decimal(i)).quantize(TWO, rounding=ROUND_HALF_UP) for i in range(grid_points)} | set(strikes))

    payoff_curve = []
    for s in sample_spots:
        exp_pnl = sum((_leg_expiry_pnl(leg, s) for leg in legs), Decimal("0"))
        # Optional current theoretical Black-Scholes estimate (distinct from expiry payoff!)
        if days_to_expiry > 0:
            theo_pnl_dec = Decimal("0")
            for leg in legs:
                inp = validate_option_inputs(
                    spot=float(s),
                    strike=float(leg.strike),
                    option_type=leg.option_type,
                    volatility=volatility,
                    risk_free_rate=risk_free_rate,
                    dividend_yield=dividend_yield,
                    days_to_expiry=days_to_expiry,
                )
                bs_val = Decimal(str(black_scholes_price(inp)["theoretical_price"]))
                leg_mtm = (bs_val - leg.premium) * leg.quantity if leg.side == "BUY" else (leg.premium - bs_val) * leg.quantity
                theo_pnl_dec += leg_mtm
            theo_pnl: Optional[float] = _r2(theo_pnl_dec)
        else:
            theo_pnl = None

        payoff_curve.append(
            {
                "spot": float(s),
                "expiry_pnl": _r2(exp_pnl),
                "theoretical_current_pnl": theo_pnl,
            }
        )

    # Exact breakeven detection across sorted critical points (0, strikes, and far right)
    critical = sorted({Decimal("0")} | set(strikes) | {max_k * Decimal("2") + Decimal("1000")})
    breakevens: List[float] = []
    for i in range(len(critical) - 1):
        x1, x2 = critical[i], critical[i + 1]
        y1 = sum((_leg_expiry_pnl(leg, x1) for leg in legs), Decimal("0"))
        y2 = sum((_leg_expiry_pnl(leg, x2) for leg in legs), Decimal("0"))
        if y1 == 0 and float(x1) > 0:
            breakevens.append(_r2(x1))
        elif (y1 < 0 and y2 > 0) or (y1 > 0 and y2 < 0):
            zero_x = x1 - y1 * (x2 - x1) / (y2 - y1)
            if zero_x > 0:
                breakevens.append(_r2(zero_x))

    # Asymptotic slopes above highest strike and at 0
    net_call_qty = sum(
        (leg.quantity if leg.side == "BUY" else -leg.quantity)
        for leg in legs
        if leg.option_type == "CALL"
    )
    eval_points = sorted({Decimal("0")} | set(strikes) | {max_k + Decimal("1000")})
    eval_pnls = [sum((_leg_expiry_pnl(leg, s) for leg in legs), Decimal("0")) for s in eval_points]

    if net_call_qty > 0:
        max_profit_val: float | str = "UNLIMITED"
    else:
        max_profit_val = _r2(max(eval_pnls))

    if net_call_qty < 0:
        max_loss_val: float | str = "UNLIMITED"
    else:
        min_pnl = min(eval_pnls)
        max_loss_val = _r2(abs(min_pnl)) if min_pnl < 0 else 0.0

    risk_reward = None
    if isinstance(max_profit_val, float) and isinstance(max_loss_val, float) and max_loss_val > 0:
        risk_reward = round(max_profit_val / max_loss_val, 2)

    return {
        "net_premium": _r2(net_premium),
        "premium_type": "NET_CREDIT" if net_premium > 0 else ("NET_DEBIT" if net_premium < 0 else "EVEN"),
        "max_profit": max_profit_val,
        "max_loss": max_loss_val,
        "breakeven_points": sorted(set(breakevens)),
        "risk_reward_ratio": risk_reward,
        "payoff_curve": payoff_curve,
        "disclosure": (
            "Expiry payoff reflects intrinsic settlement value at expiry excluding taxes/brokerage. "
            "Theoretical current P&L curve (when days_to_expiry > 0) uses constant-IV Black-Scholes estimates and differs from live market bids/asks."
        ),
    }
