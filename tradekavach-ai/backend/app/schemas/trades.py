from datetime import date, datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    document_id: str
    filename: str
    broker_name: str
    is_demo_data: bool
    fills_imported: int
    closed_trades_matched: int
    open_legs_remaining: int
    parse_warnings: List[str]


class ReconcileRequest(BaseModel):
    document_id: str
    stated_gross_pnl: Optional[float] = None
    stated_total_charges: Optional[float] = None


class ChargeBreakdownItem(BaseModel):
    charge_type: str
    amount: float
    source: str
    rule_version: str


class ExecutedTradeResponse(BaseModel):
    id: str
    symbol: str
    segment: str
    broker_name: str
    direction: str
    quantity: float
    entry_price: float
    exit_price: float
    entry_time: datetime
    exit_time: datetime
    holding_minutes: int
    turnover: float
    gross_pnl: float
    total_charges: float
    net_pnl: float
    breakeven_points: float
    charge_source: str
    rule_version: str
    is_demo_data: bool


class DashboardSummaryResponse(BaseModel):
    is_demo_data: bool
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    gross_pnl: float
    total_charges: float
    net_pnl: float
    charges_pct_of_gross: Optional[float]
    charges_breakdown: Dict[str, float]
    charge_sources: Dict[str, int]
    daily_series: List[dict]
    equity_curve: List[dict]


class PreTradeSimulationRequest(BaseModel):
    segment: str = Field(default="FNO_OPT", pattern="^(FNO_OPT|FNO_FUT|EQ_INTRADAY|EQ_DELIVERY)$")
    trade_date: Optional[date] = None
    quantity: float = Field(gt=0)
    entry_price: float = Field(gt=0)
    expected_exit_price: float = Field(gt=0)
