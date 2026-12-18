from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional


@dataclass(frozen=True)
class RiskRuleConfig:
    rule_id: str
    rule_name: str
    is_enabled: bool
    max_daily_loss: Decimal
    max_trades_per_day: int
    max_trades_per_hour: int
    max_consecutive_losses: int
    cooldown_minutes: int
    max_position_value: Optional[Decimal]
    max_position_qty: Optional[Decimal]
    max_total_exposure: Optional[Decimal]
    manual_pause_active: bool
    email_alerts_enabled: bool = False


@dataclass(frozen=True)
class RiskAlertCandidate:
    dedupe_key: str
    rule_code: str
    triggered_rule: str
    actual_value: str
    configured_threshold: str
    severity: str  # INFO | WARNING | CRITICAL
    supporting_trade_refs: List[str]
    event_date: date
    message: str
