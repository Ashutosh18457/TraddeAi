import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="trader")
    is_active = Column(Boolean, nullable=False, default=True)
    email_verified = Column(Boolean, nullable=False, default=False)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    mfa_enabled = Column(Boolean, nullable=False, default=False)
    mfa_secret_enc = Column(Text, nullable=True)
    preferred_language = Column(String(16), nullable=False, default="en")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    broker_accounts = relationship("BrokerAccount", back_populates="user", cascade="all, delete-orphan")
    uploaded_documents = relationship("UploadedDocument", back_populates="user", cascade="all, delete-orphan")
    risk_rules = relationship("RiskRule", back_populates="user", cascade="all, delete-orphan")
    consent_records = relationship("UserConsentRecord", back_populates="user", cascade="all, delete-orphan")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(255), nullable=False, unique=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_jti = Column(String(64), nullable=False, unique=True, index=True)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)
    is_revoked = Column(Boolean, nullable=False, default=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BrokerAccount(Base):
    __tablename__ = "broker_accounts"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    broker_name = Column(String(50), nullable=False)  # angelone, zerodha, upstox, groww
    account_label = Column(String(100), nullable=False)
    external_client_id_enc = Column(Text, nullable=True)
    access_token_enc = Column(Text, nullable=True)
    integration_mode = Column(String(32), nullable=False, default="MANUAL_UPLOAD")
    status = Column(String(32), nullable=False, default="ACTIVE")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    user = relationship("User", back_populates="broker_accounts")


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    broker_account_id = Column(String(36), ForeignKey("broker_accounts.id", ondelete="SET NULL"), nullable=True)
    broker_name = Column(String(50), nullable=False, default="generic")
    document_type = Column(String(32), nullable=False, default="TRADEBOOK_CSV")
    original_filename = Column(String(255), nullable=False)
    storage_path_enc = Column(Text, nullable=False)
    sha256_checksum = Column(String(64), nullable=False, index=True)
    file_size_bytes = Column(Integer, nullable=False)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    parse_status = Column(String(32), nullable=False, default="PENDING")
    parse_error = Column(Text, nullable=True)
    rows_imported = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    user = relationship("User", back_populates="uploaded_documents")
    fills = relationship("TradeFill", back_populates="document", cascade="all, delete-orphan")


class TradeFill(Base):
    __tablename__ = "trade_fills"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    broker_name = Column(String(50), nullable=False)
    exchange = Column(String(20), nullable=False, default="NSE")
    segment = Column(String(32), nullable=False)  # FNO_OPT, FNO_FUT, EQ_INTRADAY, EQ_DELIVERY
    symbol = Column(String(80), nullable=False, index=True)
    side = Column(String(8), nullable=False)  # BUY, SELL
    quantity = Column(Numeric(18, 4), nullable=False)
    price = Column(Numeric(18, 4), nullable=False)
    executed_at = Column(DateTime, nullable=False, index=True)
    external_order_id = Column(String(80), nullable=True)
    imported_brokerage = Column(Numeric(18, 4), nullable=True)
    imported_statutory_charges = Column(Numeric(18, 4), nullable=True)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    document = relationship("UploadedDocument", back_populates="fills")


class ExecutedTrade(Base):
    __tablename__ = "executed_trades"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    broker_name = Column(String(50), nullable=False)
    segment = Column(String(32), nullable=False)
    symbol = Column(String(80), nullable=False, index=True)
    direction = Column(String(10), nullable=False)  # LONG, SHORT
    quantity = Column(Numeric(18, 4), nullable=False)
    entry_price = Column(Numeric(18, 4), nullable=False)
    exit_price = Column(Numeric(18, 4), nullable=False)
    entry_time = Column(DateTime, nullable=False)
    exit_time = Column(DateTime, nullable=False, index=True)
    trade_date = Column(Date, nullable=False, index=True)
    holding_minutes = Column(Integer, nullable=False, default=0)
    turnover = Column(Numeric(18, 4), nullable=False)
    gross_pnl = Column(Numeric(18, 4), nullable=False)
    total_charges = Column(Numeric(18, 4), nullable=False)
    net_pnl = Column(Numeric(18, 4), nullable=False)
    breakeven_points = Column(Numeric(18, 4), nullable=False)
    charge_source = Column(String(24), nullable=False)  # ACTUAL_IMPORTED | ESTIMATED_RULE | MIXED
    rule_version = Column(String(40), nullable=False)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    charges = relationship("Charge", back_populates="executed_trade", cascade="all, delete-orphan")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=True)
    broker_name = Column(String(50), nullable=False)
    txn_type = Column(String(32), nullable=False)  # TRADE_SETTLEMENT, BROKERAGE, TAX_LEVY, PAYIN, PAYOUT
    amount = Column(Numeric(18, 4), nullable=False)
    txn_date = Column(Date, nullable=False, index=True)
    description = Column(String(255), nullable=True)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Charge(Base):
    __tablename__ = "charges"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    executed_trade_id = Column(String(36), ForeignKey("executed_trades.id", ondelete="CASCADE"), nullable=False, index=True)
    charge_type = Column(String(32), nullable=False)  # BROKERAGE, STT, EXCHANGE_TXN, SEBI, STAMP_DUTY, GST, DP_CHARGE
    amount = Column(Numeric(18, 4), nullable=False)
    source = Column(String(24), nullable=False)  # ACTUAL_IMPORTED | ESTIMATED_RULE
    rule_version = Column(String(40), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    executed_trade = relationship("ExecutedTrade", back_populates="charges")


class DailyPnL(Base):
    __tablename__ = "daily_pnl"
    __table_args__ = (UniqueConstraint("user_id", "trade_date", "is_demo_data", name="uq_user_date_demo"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    trade_date = Column(Date, nullable=False, index=True)
    trades_count = Column(Integer, nullable=False, default=0)
    winning_trades = Column(Integer, nullable=False, default=0)
    gross_pnl = Column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    total_charges = Column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    net_pnl = Column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    is_demo_data = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class RiskRule(Base):
    __tablename__ = "risk_rules"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_name = Column(String(100), nullable=False, default="Default Risk Profile")
    is_enabled = Column(Boolean, nullable=False, default=True)
    max_daily_loss = Column(Numeric(18, 2), nullable=False, default=Decimal("5000.00"))
    max_trades_per_day = Column(Integer, nullable=False, default=10)
    max_trades_per_hour = Column(Integer, nullable=False, default=4)
    max_consecutive_losses = Column(Integer, nullable=False, default=3)
    cooldown_minutes = Column(Integer, nullable=False, default=15)
    max_position_value = Column(Numeric(18, 2), nullable=True)
    max_position_qty = Column(Numeric(18, 2), nullable=True)
    max_total_exposure = Column(Numeric(18, 2), nullable=True)
    manual_pause_active = Column(Boolean, nullable=False, default=False)
    email_alerts_enabled = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="risk_rules")


class RiskRuleHistory(Base):
    __tablename__ = "risk_rule_history"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    risk_rule_id = Column(String(36), ForeignKey("risk_rules.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(24), nullable=False)  # CREATED, UPDATED, ENABLED, DISABLED, DELETED
    snapshot_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class RiskRuleEvent(Base):
    __tablename__ = "risk_rule_events"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    risk_rule_id = Column(String(36), ForeignKey("risk_rules.id", ondelete="SET NULL"), nullable=True)
    rule_code = Column(String(48), nullable=False)  # DAILY_LOSS, CONSECUTIVE_LOSS, POSITION_SIZE, TRADE_FREQUENCY
    event_status = Column(String(24), nullable=False)  # PASS, WARNING, BREACHED
    observed_value = Column(String(64), nullable=False)
    threshold_value = Column(String(64), nullable=False)
    supporting_trade_ids_json = Column(Text, nullable=True)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    event_date = Column(Date, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class RiskAlert(Base):
    __tablename__ = "risk_alerts"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_user_alert_dedupe"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    risk_rule_id = Column(String(36), ForeignKey("risk_rules.id", ondelete="SET NULL"), nullable=True)
    dedupe_key = Column(String(128), nullable=False)
    triggered_rule = Column(String(100), nullable=False)
    actual_value = Column(String(64), nullable=False)
    configured_threshold = Column(String(64), nullable=False)
    severity = Column(String(16), nullable=False, default="WARNING")  # INFO, WARNING, CRITICAL
    resolution_status = Column(String(24), nullable=False, default="OPEN")  # OPEN, ACKNOWLEDGED, RESOLVED
    supporting_trade_refs_json = Column(Text, nullable=True)
    message = Column(Text, nullable=False)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    triggered_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    acknowledged_at = Column(DateTime, nullable=True)


class CooldownSession(Base):
    __tablename__ = "cooldown_sessions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    reason = Column(String(200), nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    ended_at = Column(DateTime, nullable=True)
    acknowledged = Column(Boolean, nullable=False, default=False)
    status = Column(String(24), nullable=False, default="ACTIVE")  # ACTIVE, COMPLETED, ENDED_EARLY


class RiskDailySnapshot(Base):
    __tablename__ = "risk_daily_snapshots"
    __table_args__ = (UniqueConstraint("user_id", "snapshot_date", "is_demo_data", name="uq_risk_daily_snap"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_date = Column(Date, nullable=False, index=True)
    realized_net_pnl = Column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    remaining_loss_allowance = Column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    trades_count = Column(Integer, nullable=False, default=0)
    max_consecutive_losses = Column(Integer, nullable=False, default=0)
    rules_breached_count = Column(Integer, nullable=False, default=0)
    overall_status = Column(String(24), nullable=False, default="SAFE")  # SAFE, WARNING, BREACHED
    is_demo_data = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class BehavioralInsight(Base):
    __tablename__ = "behavioral_insights"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=True)
    executed_trade_id = Column(String(36), ForeignKey("executed_trades.id", ondelete="CASCADE"), nullable=True)
    pattern_code = Column(String(40), nullable=False)  # OVERTRADING, RAPID_SIZE_ESCALATION, OVERSIZED_POSITION, FEE_DRAG
    severity = Column(String(16), nullable=False, default="INFO")
    observation_text = Column(Text, nullable=False)
    supporting_metrics_json = Column(Text, nullable=True)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class TradingJournal(Base):
    __tablename__ = "trading_journals"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    executed_trade_id = Column(String(36), ForeignKey("executed_trades.id", ondelete="SET NULL"), nullable=True, index=True)
    trade_date = Column(Date, nullable=False, default=date.today, index=True)
    setup_tag = Column(String(64), nullable=True)
    setup_name = Column(String(100), nullable=True)
    entry_reason = Column(Text, nullable=True)
    exit_reason = Column(Text, nullable=True)
    observations = Column(Text, nullable=True)
    notes = Column(Text, nullable=False)
    rule_followed = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    tag_links = relationship("TradingJournalTag", back_populates="journal", cascade="all, delete-orphan")


class TradeTag(Base):
    __tablename__ = "trade_tags"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_user_tag_name"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(50), nullable=False)
    color = Column(String(24), nullable=False, default="emerald")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class TradingJournalTag(Base):
    __tablename__ = "trading_journal_tags"
    __table_args__ = (UniqueConstraint("journal_id", "tag_id", name="uq_journal_tag"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    journal_id = Column(String(36), ForeignKey("trading_journals.id", ondelete="CASCADE"), nullable=False, index=True)
    tag_id = Column(String(36), ForeignKey("trade_tags.id", ondelete="CASCADE"), nullable=False, index=True)

    journal = relationship("TradingJournal", back_populates="tag_links")
    tag = relationship("TradeTag")


class BehaviourAnalysisSnapshot(Base):
    __tablename__ = "behaviour_analysis_snapshots"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    date_from = Column(Date, nullable=True)
    date_to = Column(Date, nullable=True)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    trades_analyzed = Column(Integer, nullable=False, default=0)
    snapshot_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class DisciplineScoreHistory(Base):
    __tablename__ = "discipline_score_history"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_id = Column(String(36), ForeignKey("behaviour_analysis_snapshots.id", ondelete="SET NULL"), nullable=True)
    date_from = Column(Date, nullable=True)
    date_to = Column(Date, nullable=True)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    score = Column(Integer, nullable=True)  # Nullable when data is insufficient
    confidence = Column(String(24), nullable=False, default="INSUFFICIENT")
    components_json = Column(Text, nullable=False)
    methodology_version = Column(String(32), nullable=False, default="DISCIPLINE_V1")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class InsightEvidence(Base):
    __tablename__ = "insight_evidence"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    insight_id = Column(String(36), ForeignKey("behavioral_insights.id", ondelete="CASCADE"), nullable=False, index=True)
    executed_trade_id = Column(String(36), ForeignKey("executed_trades.id", ondelete="SET NULL"), nullable=True)
    metric_name = Column(String(64), nullable=False)
    metric_value = Column(String(64), nullable=False)
    baseline_value = Column(String(64), nullable=True)
    detail_text = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Report(Base):
    __tablename__ = "reports"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report_type = Column(String(32), nullable=False, default="TRUEPROFIT_PDF")
    period_start = Column(Date, nullable=True)
    period_end = Column(Date, nullable=True)
    summary_json = Column(Text, nullable=False)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(64), nullable=False, index=True)
    resource_type = Column(String(48), nullable=True)
    resource_id = Column(String(64), nullable=True)
    ip_address = Column(String(64), nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class UserConsentRecord(Base):
    __tablename__ = "user_consent_records"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    consent_type = Column(String(64), nullable=False)  # DATA_PROCESSING, BROKER_SYNC, NON_ADVISORY_TERMS
    consent_version = Column(String(24), nullable=False, default="v1.0")
    granted = Column(Boolean, nullable=False, default=True)
    granted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    revoked_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="consent_records")


class OptionAnalysisSession(Base):
    __tablename__ = "option_analysis_sessions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_type = Column(String(32), nullable=False)  # GREEKS, THETA_DECAY, IMPLIED_VOL, PAYOFF
    underlying_symbol = Column(String(48), nullable=False, default="MANUAL")
    inputs_json = Column(Text, nullable=False)
    results_json = Column(Text, nullable=False)
    model_version = Column(String(40), nullable=False, default="BLACK_SCHOLES_EUR_V1")
    data_source = Column(String(32), nullable=False, default="MANUAL_INPUT")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class OptionStrategySession(Base):
    __tablename__ = "option_strategy_sessions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    strategy_code = Column(String(48), nullable=False)
    underlying_symbol = Column(String(48), nullable=False, default="MANUAL")
    legs_json = Column(Text, nullable=False)
    summary_json = Column(Text, nullable=False)
    model_version = Column(String(40), nullable=False, default="PAYOFF_DEC_V1")
    data_source = Column(String(32), nullable=False, default="MANUAL_INPUT")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class OptionScenarioResult(Base):
    __tablename__ = "option_scenario_results"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    underlying_symbol = Column(String(48), nullable=False, default="MANUAL")
    base_inputs_json = Column(Text, nullable=False)
    scenarios_json = Column(Text, nullable=False)
    model_version = Column(String(40), nullable=False, default="SCENARIO_BS_V1")
    data_source = Column(String(32), nullable=False, default="HYPOTHETICAL_SIMULATION")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class OptionMarketSnapshot(Base):
    __tablename__ = "option_market_snapshots"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    underlying_symbol = Column(String(48), nullable=False, index=True)
    spot_price = Column(Numeric(18, 4), nullable=False)
    strike_price = Column(Numeric(18, 4), nullable=True)
    expiry_date = Column(Date, nullable=True)
    implied_volatility = Column(Numeric(10, 6), nullable=False)
    data_source = Column(String(32), nullable=False, default="MANUAL_INPUT")  # MANUAL_INPUT | AUTHORIZED_FEED | HISTORICAL_IMPORT
    observed_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class OptionCalculationHistory(Base):
    __tablename__ = "option_calculation_history"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(32), nullable=False, index=True)  # GREEKS | THETA | IV | PAYOFF | STRATEGY | SCENARIO
    title = Column(String(120), nullable=False)
    inputs_json = Column(Text, nullable=False)
    outputs_json = Column(Text, nullable=False)
    model_version = Column(String(40), nullable=False, default="OPTIONLENS_V1")
    data_source = Column(String(32), nullable=False, default="MANUAL_INPUT")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class GeneratedReport(Base):
    __tablename__ = "generated_reports"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report_type = Column(String(24), nullable=False, index=True)  # DAILY | WEEKLY | MONTHLY | CUSTOM
    period_start = Column(Date, nullable=False, index=True)
    period_end = Column(Date, nullable=False, index=True)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    status = Column(String(24), nullable=False, default="COMPLETED")  # PENDING | COMPLETED | FAILED
    calculation_version = Column(String(40), nullable=False, default="TRADEREPORT_V1")
    ai_provider = Column(String(40), nullable=False, default="DETERMINISTIC_ENGINE")
    ai_model = Column(String(64), nullable=True)
    payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    sections = relationship("ReportSection", back_populates="report", cascade="all, delete-orphan")
    insights = relationship("ReportInsight", back_populates="report", cascade="all, delete-orphan")


class ReportSection(Base):
    __tablename__ = "report_sections"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("generated_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    section_key = Column(String(40), nullable=False)  # PNL | CHARGES | BEHAVIOUR | RISK | OPTIONS | SCORECARD
    title = Column(String(120), nullable=False)
    content_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    report = relationship("GeneratedReport", back_populates="sections")


class ReportInsight(Base):
    __tablename__ = "report_insights"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("generated_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(32), nullable=False)  # CHARGES | PNL | BEHAVIOUR | RISK | OPTIONS
    headline = Column(String(200), nullable=False)
    narrative = Column(Text, nullable=False)
    evidence_json = Column(Text, nullable=False)
    provider = Column(String(40), nullable=False, default="DETERMINISTIC_ENGINE")
    model_name = Column(String(64), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    report = relationship("GeneratedReport", back_populates="insights")


class PerformanceScoreHistory(Base):
    __tablename__ = "performance_score_history"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report_id = Column(String(36), ForeignKey("generated_reports.id", ondelete="SET NULL"), nullable=True)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    is_demo_data = Column(Boolean, nullable=False, default=False)
    overall_score = Column(Integer, nullable=True)
    confidence = Column(String(24), nullable=False, default="INSUFFICIENT")
    components_json = Column(Text, nullable=False)
    methodology_version = Column(String(32), nullable=False, default="SCORECARD_V1")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class ReportGenerationJob(Base):
    __tablename__ = "report_generation_jobs"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_report_job_dedupe"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report_id = Column(String(36), ForeignKey("generated_reports.id", ondelete="SET NULL"), nullable=True)
    job_type = Column(String(24), nullable=False)  # MANUAL | SCHEDULED_DAILY | SCHEDULED_WEEKLY | SCHEDULED_MONTHLY
    dedupe_key = Column(String(128), nullable=False)
    status = Column(String(24), nullable=False, default="QUEUED")  # QUEUED | RUNNING | COMPLETED | FAILED
    attempts = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)


class ReportExportHistory(Base):
    __tablename__ = "report_export_history"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report_id = Column(String(36), ForeignKey("generated_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    export_format = Column(String(16), nullable=False)  # PDF | CSV | XLSX
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class ReportSchedule(Base):
    __tablename__ = "report_schedules"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    daily_enabled = Column(Boolean, nullable=False, default=False)
    weekly_enabled = Column(Boolean, nullable=False, default=False)
    monthly_enabled = Column(Boolean, nullable=False, default=False)
    timezone = Column(String(64), nullable=False, default="Asia/Kolkata")
    email_delivery_consented = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


# ─────────────────────────────────────────────────────────────────────────────
# Phase 11 — Real Market Data & Production-Grade ML Prediction Engine Entities
# ─────────────────────────────────────────────────────────────────────────────


class MarketDataset(Base):
    __tablename__ = "market_datasets"
    __table_args__ = (UniqueConstraint("user_id", "symbol", "timeframe", "source_type", name="uq_user_sym_tf_source"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(24), nullable=False, index=True)
    timeframe = Column(String(12), nullable=False, default="1d")  # 5m, 15m, 1h, 1d
    source_name = Column(String(64), nullable=False, default="csv_local")
    source_type = Column(String(24), nullable=False, default="SYNTHETIC")  # REAL_MARKET | SYNTHETIC
    market_region = Column(String(16), nullable=False, default="GLOBAL", index=True)  # INDIA | GLOBAL
    exchange = Column(String(16), nullable=False, default="NASDAQ")
    timezone = Column(String(32), nullable=False, default="UTC")
    currency = Column(String(8), nullable=False, default="USD")
    data_source = Column(String(24), nullable=False, default="SYNTHETIC")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class MarketBar(Base):
    __tablename__ = "market_bars"
    __table_args__ = (
        UniqueConstraint("market_region", "symbol", "timeframe", "timestamp", "data_source", name="uq_market_bar_key"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    market_region = Column(String(16), nullable=False, index=True)
    exchange = Column(String(16), nullable=False)
    timezone = Column(String(32), nullable=False)
    currency = Column(String(8), nullable=False)
    data_source = Column(String(24), nullable=False)
    symbol = Column(String(24), nullable=False, index=True)
    timeframe = Column(String(12), nullable=False, default="1d")
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    open = Column(Numeric(18, 6), nullable=False)
    high = Column(Numeric(18, 6), nullable=False)
    low = Column(Numeric(18, 6), nullable=False)
    close = Column(Numeric(18, 6), nullable=False)
    volume = Column(Numeric(20, 4), nullable=False, default=0)
    provider_name = Column(String(64), nullable=False, default="local_csv")
    ingested_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id = Column(String(36), ForeignKey("market_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    version = Column(String(80), nullable=False, unique=True, index=True)
    checksum_sha256 = Column(String(64), nullable=False, index=True)
    source_type = Column(String(24), nullable=False)
    row_count = Column(Integer, nullable=False)
    first_timestamp = Column(String(64), nullable=False)
    last_timestamp = Column(String(64), nullable=False)
    missing_candle_count = Column(Integer, nullable=False, default=0)
    corporate_action_adjusted = Column(Boolean, nullable=False, default=False)
    metadata_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class MLTrainingRun(Base):
    __tablename__ = "ml_training_runs"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True)
    symbol = Column(String(24), nullable=False, index=True)
    timeframe = Column(String(12), nullable=False, default="1d")
    model_name = Column(String(32), nullable=False)  # random_forest | xgboost
    feature_set = Column(String(24), nullable=False, default="advanced")
    calibration_method = Column(String(24), nullable=False, default="platt")
    source_type = Column(String(24), nullable=False, default="SYNTHETIC")
    market_region = Column(String(16), nullable=False, default="GLOBAL", index=True)
    exchange = Column(String(16), nullable=False, default="NASDAQ")
    timezone = Column(String(32), nullable=False, default="UTC")
    currency = Column(String(8), nullable=False, default="USD")
    data_source = Column(String(24), nullable=False, default="SYNTHETIC")
    seed = Column(Integer, nullable=False, default=42)
    status = Column(String(24), nullable=False, default="COMPLETED")
    config_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class MLModelVersion(Base):
    __tablename__ = "ml_model_versions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    training_run_id = Column(String(36), ForeignKey("ml_training_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    model_version = Column(String(96), nullable=False, index=True)
    symbol = Column(String(24), nullable=False, index=True)
    timeframe = Column(String(12), nullable=False, default="1d")
    model_name = Column(String(32), nullable=False)
    source_type = Column(String(24), nullable=False, default="SYNTHETIC")
    readiness_status = Column(String(24), nullable=False, default="RESEARCH_ONLY")  # RESEARCH_ONLY | CANDIDATE | PRODUCTION_READY
    is_production_ready = Column(Boolean, nullable=False, default=False)
    market_region = Column(String(16), nullable=False, default="GLOBAL", index=True)
    exchange = Column(String(16), nullable=False, default="NASDAQ")
    timezone = Column(String(32), nullable=False, default="UTC")
    currency = Column(String(8), nullable=False, default="USD")
    data_source = Column(String(24), nullable=False, default="SYNTHETIC")
    is_champion = Column(Boolean, nullable=False, default=False)
    artifact_path = Column(String(512), nullable=True)
    artifact_sha256 = Column(String(64), nullable=True)
    parent_version_id = Column(String(36), nullable=True)
    blockers_json = Column(Text, nullable=False, default="[]")
    feature_importance_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class MLValidationMetric(Base):
    __tablename__ = "ml_validation_metrics"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    model_version_id = Column(String(36), ForeignKey("ml_model_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    oos_rows = Column(Integer, nullable=False, default=0)
    overall_accuracy = Column(Numeric(10, 6), nullable=False)
    overall_log_loss = Column(Numeric(10, 6), nullable=False)
    raw_brier_score = Column(Numeric(10, 6), nullable=True)
    calibrated_brier_score = Column(Numeric(10, 6), nullable=True)
    calibrated_ece = Column(Numeric(10, 6), nullable=True)
    all_leakage_checks_passed = Column(Boolean, nullable=False, default=True)
    folds_json = Column(Text, nullable=False, default="[]")
    calibration_json = Column(Text, nullable=False, default="{}")
    regime_performance_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class MLPrediction(Base):
    __tablename__ = "ml_predictions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(24), nullable=False, index=True)
    timeframe = Column(String(12), nullable=False, default="1d")
    signal = Column(String(16), nullable=False)  # BULLISH | BEARISH | NEUTRAL | NO_TRADE
    probability_up = Column(Numeric(10, 6), nullable=False)
    rf_probability_up = Column(Numeric(10, 6), nullable=False)
    xgb_probability_up = Column(Numeric(10, 6), nullable=False)
    market_regime = Column(String(32), nullable=False)
    confidence_level = Column(String(32), nullable=False)
    data_quality_status = Column(String(32), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class MLPredictionExplanation(Base):
    __tablename__ = "ml_prediction_explanations"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_id = Column(String(36), ForeignKey("ml_predictions.id", ondelete="CASCADE"), nullable=False, index=True)
    explanations_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class PaperTrade(Base):
    __tablename__ = "paper_trades"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_id = Column(String(36), ForeignKey("ml_predictions.id", ondelete="SET NULL"), nullable=True)
    symbol = Column(String(24), nullable=False, index=True)
    side = Column(String(8), nullable=False)  # BUY | SELL
    quantity = Column(Numeric(18, 4), nullable=False)
    entry_price = Column(Numeric(18, 4), nullable=False)
    exit_price = Column(Numeric(18, 4), nullable=True)
    entry_cost = Column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    exit_cost = Column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    realized_pnl = Column(Numeric(18, 4), nullable=True)
    status = Column(String(16), nullable=False, default="OPEN")  # OPEN | CLOSED
    signal_source = Column(String(48), nullable=False, default="AMIE_ENSEMBLE")
    entry_time = Column(DateTime, nullable=False, default=datetime.utcnow)
    exit_time = Column(DateTime, nullable=True)


class MLPerformanceMetric(Base):
    __tablename__ = "ml_performance_metrics"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    model_version_id = Column(String(36), ForeignKey("ml_model_versions.id", ondelete="SET NULL"), nullable=True)
    metric_scope = Column(String(32), nullable=False, default="MONITORING")  # BACKTEST | PAPER | MONITORING
    status = Column(String(24), nullable=False, default="HEALTHY")
    metrics_json = Column(Text, nullable=False)
    alerts_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
