from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class RiskRuleCreateRequest(BaseModel):
    rule_name: str = Field(default="Custom Risk Profile", min_length=2, max_length=100)
    is_enabled: bool = True
    max_daily_loss: float = Field(default=2000.0, gt=0)
    max_trades_per_day: int = Field(default=15, ge=1, le=500)
    max_trades_per_hour: int = Field(default=5, ge=1, le=100)
    max_consecutive_losses: int = Field(default=3, ge=1, le=50)
    cooldown_minutes: int = Field(default=30, ge=1, le=1440)
    max_position_value: Optional[float] = Field(default=None, gt=0)
    max_position_qty: Optional[float] = Field(default=None, gt=0)
    max_total_exposure: Optional[float] = Field(default=None, gt=0)
    manual_pause_active: bool = False
    email_alerts_enabled: bool = False


class RiskRuleUpdateRequest(BaseModel):
    rule_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    is_enabled: Optional[bool] = None
    max_daily_loss: Optional[float] = Field(default=None, gt=0)
    max_trades_per_day: Optional[int] = Field(default=None, ge=1, le=500)
    max_trades_per_hour: Optional[int] = Field(default=None, ge=1, le=100)
    max_consecutive_losses: Optional[int] = Field(default=None, ge=1, le=50)
    cooldown_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    max_position_value: Optional[float] = Field(default=None, gt=0)
    max_position_qty: Optional[float] = Field(default=None, gt=0)
    max_total_exposure: Optional[float] = Field(default=None, gt=0)
    manual_pause_active: Optional[bool] = None
    email_alerts_enabled: Optional[bool] = None


class RiskRuleResponse(BaseModel):
    id: str
    rule_name: str
    is_enabled: bool
    max_daily_loss: float
    max_trades_per_day: int
    max_trades_per_hour: int
    max_consecutive_losses: int
    cooldown_minutes: int
    max_position_value: Optional[float]
    max_position_qty: Optional[float]
    max_total_exposure: Optional[float]
    manual_pause_active: bool
    email_alerts_enabled: bool
    updated_at: datetime


class CooldownStartRequest(BaseModel):
    reason: str = Field(default="Manual risk cooldown pause", min_length=2, max_length=200)
    duration_minutes: int = Field(default=30, ge=1, le=1440)
    acknowledged: bool = True


class RiskAlertResponse(BaseModel):
    id: str
    triggered_rule: str
    actual_value: str
    configured_threshold: str
    severity: str
    resolution_status: str
    supporting_trade_refs: List[str]
    message: str
    is_demo_data: bool
    triggered_at: datetime
    acknowledged_at: Optional[datetime]
