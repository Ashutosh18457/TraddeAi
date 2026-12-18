from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ReportGenerateRequest(BaseModel):
    report_type: str = Field(default="DAILY", pattern="^(DAILY|WEEKLY|MONTHLY|CUSTOM)$")
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    is_demo_data: bool = False


class CustomReportRequest(BaseModel):
    period_start: date
    period_end: date
    is_demo_data: bool = False


class ReportScheduleUpdateRequest(BaseModel):
    daily_enabled: Optional[bool] = None
    weekly_enabled: Optional[bool] = None
    monthly_enabled: Optional[bool] = None
    timezone: Optional[str] = Field(default=None, max_length=64)
    email_delivery_consented: Optional[bool] = None


class GeneratedReportSummary(BaseModel):
    id: str
    report_type: str
    period_start: date
    period_end: date
    is_demo_data: bool
    status: str
    calculation_version: str
    ai_provider: str
    ai_model: Optional[str]
    net_pnl: float
    total_trades: int
    overall_score: Optional[int]
    created_at: datetime


class ReportListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[GeneratedReportSummary]
