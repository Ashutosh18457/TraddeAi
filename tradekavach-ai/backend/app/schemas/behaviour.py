from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class JournalCreateRequest(BaseModel):
    executed_trade_id: Optional[str] = None
    trade_date: Optional[date] = None
    setup_name: Optional[str] = Field(default=None, max_length=100)
    entry_reason: Optional[str] = Field(default=None, max_length=2000)
    exit_reason: Optional[str] = Field(default=None, max_length=2000)
    observations: Optional[str] = Field(default=None, max_length=2000)
    notes: str = Field(min_length=1, max_length=4000)
    rule_followed: bool = True
    tags: List[str] = Field(default_factory=list, max_length=10)


class JournalUpdateRequest(BaseModel):
    executed_trade_id: Optional[str] = None
    trade_date: Optional[date] = None
    setup_name: Optional[str] = Field(default=None, max_length=100)
    entry_reason: Optional[str] = Field(default=None, max_length=2000)
    exit_reason: Optional[str] = Field(default=None, max_length=2000)
    observations: Optional[str] = Field(default=None, max_length=2000)
    notes: Optional[str] = Field(default=None, min_length=1, max_length=4000)
    rule_followed: Optional[bool] = None
    tags: Optional[List[str]] = Field(default=None, max_length=10)


class JournalEntryResponse(BaseModel):
    id: str
    executed_trade_id: Optional[str]
    trade_symbol: Optional[str] = None
    trade_date: date
    setup_name: Optional[str]
    entry_reason: Optional[str]
    exit_reason: Optional[str]
    observations: Optional[str]
    notes: str
    rule_followed: bool
    tags: List[str]
    created_at: datetime
    updated_at: datetime


class JournalListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[JournalEntryResponse]


class BehaviourOverviewResponse(BaseModel):
    is_demo_data: bool
    date_from: Optional[date]
    date_to: Optional[date]
    total_trades_analyzed: int
    overtrading: Dict[str, Any]
    revenge_patterns: Dict[str, Any]
    position_sizing: Dict[str, Any]
    win_loss: Dict[str, Any]
    time_analysis: Dict[str, Any]
    discipline_score: Dict[str, Any]
    ai_explanations: Dict[str, Any]
