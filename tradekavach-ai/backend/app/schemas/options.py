from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class GreeksRequest(BaseModel):
    underlying_symbol: str = Field(default="NIFTY", max_length=48)
    spot: float = Field(gt=0)
    strike: float = Field(gt=0)
    option_type: str = Field(pattern="^(CALL|PUT|call|put)$")
    volatility: float = Field(gt=0, le=5.0)
    risk_free_rate: float = Field(default=0.07, ge=-0.10, le=0.50)
    dividend_yield: float = Field(default=0.0, ge=0.0, le=0.50)
    days_to_expiry: Optional[float] = Field(default=None, ge=0)
    expiry_datetime: Optional[datetime] = None


class ThetaDecayRequest(BaseModel):
    underlying_symbol: str = Field(default="NIFTY", max_length=48)
    spot: float = Field(gt=0)
    strike: float = Field(gt=0)
    option_type: str = Field(pattern="^(CALL|PUT|call|put)$")
    days_to_expiry: float = Field(ge=0)
    volatility: float = Field(gt=0, le=5.0)
    risk_free_rate: float = Field(default=0.07, ge=-0.10, le=0.50)
    dividend_yield: float = Field(default=0.0, ge=0.0, le=0.50)
    comparison_expiries_days: Optional[List[float]] = None


class StrikeQuoteInput(BaseModel):
    strike: float = Field(gt=0)
    market_price: float = Field(gt=0)
    option_type: Optional[str] = None


class ExpiryQuoteInput(BaseModel):
    days_to_expiry: float = Field(gt=0)
    market_price: float = Field(gt=0)


class ImpliedVolatilityRequest(BaseModel):
    underlying_symbol: str = Field(default="NIFTY", max_length=48)
    market_price: float = Field(gt=0)
    spot: float = Field(gt=0)
    strike: float = Field(gt=0)
    option_type: str = Field(pattern="^(CALL|PUT|call|put)$")
    days_to_expiry: float = Field(gt=0)
    risk_free_rate: float = Field(default=0.07, ge=-0.10, le=0.50)
    dividend_yield: float = Field(default=0.0, ge=0.0, le=0.50)
    strike_quotes: Optional[List[StrikeQuoteInput]] = None
    expiry_quotes: Optional[List[ExpiryQuoteInput]] = None
    save_snapshot: bool = False


class OptionLegInput(BaseModel):
    option_type: str = Field(pattern="^(CALL|PUT|call|put)$")
    side: str = Field(pattern="^(BUY|SELL|buy|sell)$")
    strike: float = Field(gt=0)
    premium: float = Field(ge=0)
    quantity: float = Field(gt=0)


class PayoffRequest(BaseModel):
    underlying_symbol: str = Field(default="NIFTY", max_length=48)
    current_spot: float = Field(gt=0)
    legs: List[OptionLegInput] = Field(min_length=1, max_length=12)
    days_to_expiry: float = Field(default=0.0, ge=0)
    volatility: float = Field(default=0.20, gt=0, le=5.0)
    risk_free_rate: float = Field(default=0.07, ge=-0.10, le=0.50)
    dividend_yield: float = Field(default=0.0, ge=0.0, le=0.50)


class ScenarioRequest(BaseModel):
    underlying_symbol: str = Field(default="NIFTY", max_length=48)
    spot: float = Field(gt=0)
    strike: float = Field(gt=0)
    option_type: str = Field(pattern="^(CALL|PUT|call|put)$")
    days_to_expiry: float = Field(ge=0)
    volatility: float = Field(gt=0, le=5.0)
    risk_free_rate: float = Field(default=0.07, ge=-0.10, le=0.50)
    dividend_yield: float = Field(default=0.0, ge=0.0, le=0.50)
    custom_spot_shift_pct: Optional[float] = Field(default=None, ge=-80, le=200)
    custom_iv_shift_pct: Optional[float] = Field(default=None, ge=-90, le=300)
    custom_days_elapsed: Optional[float] = Field(default=None, ge=0)
    custom_rate_shift_pct: Optional[float] = Field(default=None, ge=-10, le=20)


class StrategySimulateRequest(BaseModel):
    underlying_symbol: str = Field(default="NIFTY", max_length=48)
    strategy_code: str
    spot: float = Field(gt=0)
    step_width: float = Field(default=100.0, gt=0)
    quantity: float = Field(default=75.0, gt=0)
    days_to_expiry: float = Field(default=7.0, ge=0)
    volatility: float = Field(default=0.18, gt=0, le=5.0)
    risk_free_rate: float = Field(default=0.07, ge=-0.10, le=0.50)
    dividend_yield: float = Field(default=0.0, ge=0.0, le=0.50)
    custom_legs: Optional[List[OptionLegInput]] = None


class HistorySaveRequest(BaseModel):
    category: str = Field(pattern="^(GREEKS|THETA|IV|PAYOFF|STRATEGY|SCENARIO)$")
    title: str = Field(min_length=2, max_length=120)
    inputs: Dict[str, Any]
    outputs: Dict[str, Any]
    data_source: str = Field(default="MANUAL_INPUT", max_length=32)
