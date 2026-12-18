from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Optional


OptionType = Literal["CALL", "PUT"]


class OptionsValidationError(ValueError):
    """Raised when option contract or market inputs violate mathematical bounds."""


@dataclass(frozen=True)
class ValidatedOptionInputs:
    spot: float
    strike: float
    time_to_expiry_years: float
    days_to_expiry: float
    volatility: float  # annualized decimal, e.g. 0.20 for 20%
    risk_free_rate: float  # annualized decimal, e.g. 0.07 for 7%
    dividend_yield: float  # annualized decimal
    option_type: OptionType
    is_at_expiry: bool


def resolve_time_to_expiry(
    days_to_expiry: Optional[float] = None,
    expiry_datetime: Optional[datetime] = None,
    reference_datetime: Optional[datetime] = None,
) -> tuple[float, float]:
    """Resolve (time_to_expiry_years, days_to_expiry) safely."""
    if expiry_datetime is not None:
        ref = reference_datetime or datetime.now(timezone.utc)
        exp = expiry_datetime
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        diff_days = (exp - ref).total_seconds() / 86400.0
        if diff_days < 0:
            raise OptionsValidationError("Expiry date/time cannot be in the past.")
        return diff_days / 365.0, diff_days

    if days_to_expiry is None:
        raise OptionsValidationError("Either days_to_expiry or expiry_datetime must be provided.")
    if days_to_expiry < 0:
        raise OptionsValidationError("days_to_expiry cannot be negative.")
    return days_to_expiry / 365.0, float(days_to_expiry)


def validate_option_inputs(
    spot: float,
    strike: float,
    option_type: str,
    volatility: Optional[float] = 0.20,
    risk_free_rate: float = 0.07,
    dividend_yield: float = 0.0,
    days_to_expiry: Optional[float] = None,
    expiry_datetime: Optional[datetime] = None,
    reference_datetime: Optional[datetime] = None,
    require_positive_vol: bool = True,
) -> ValidatedOptionInputs:
    """Validate all Black-Scholes contract and market inputs."""
    if spot <= 0:
        raise OptionsValidationError("Underlying spot price must be greater than zero.")
    if strike <= 0:
        raise OptionsValidationError("Strike price must be greater than zero.")

    opt = option_type.strip().upper()
    if opt not in ("CALL", "PUT"):
        raise OptionsValidationError("option_type must be 'CALL' or 'PUT'.")

    vol = 0.20 if volatility is None else float(volatility)
    if require_positive_vol and (vol <= 0 or vol > 5.0):
        raise OptionsValidationError("Implied volatility must be > 0 and <= 5.0 (500% annualized).")

    if risk_free_rate < -0.10 or risk_free_rate > 0.50:
        raise OptionsValidationError("Risk-free interest rate must be between -10% and +50%.")
    if dividend_yield < 0 or dividend_yield > 0.50:
        raise OptionsValidationError("Dividend yield must be between 0% and 50%.")

    t_years, dte = resolve_time_to_expiry(days_to_expiry, expiry_datetime, reference_datetime)
    is_at_expiry = t_years <= 1e-8

    return ValidatedOptionInputs(
        spot=float(spot),
        strike=float(strike),
        time_to_expiry_years=t_years,
        days_to_expiry=dte,
        volatility=vol,
        risk_free_rate=float(risk_free_rate),
        dividend_yield=float(dividend_yield),
        option_type=opt,  # type: ignore[arg-type]
        is_at_expiry=is_at_expiry,
    )
