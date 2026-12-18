"""Phase 3 RiskKavach tables and RiskRule extensions

Revision ID: 20261218_0003
Revises: 20261218_0002
Create Date: 2026-12-18 16:15:00
"""
from alembic import op
import sqlalchemy as sa

revision = "20261218_0003"
down_revision = "20261218_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("risk_rules", sa.Column("rule_name", sa.String(100), nullable=False, server_default="Default Risk Profile"))
    op.add_column("risk_rules", sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column("risk_rules", sa.Column("max_trades_per_hour", sa.Integer(), nullable=False, server_default="4"))
    op.add_column("risk_rules", sa.Column("max_position_qty", sa.Numeric(18, 2), nullable=True))
    op.add_column("risk_rules", sa.Column("max_total_exposure", sa.Numeric(18, 2), nullable=True))
    op.add_column("risk_rules", sa.Column("email_alerts_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("risk_rules", sa.Column("created_at", sa.DateTime(), nullable=True))

    op.create_table(
        "risk_rule_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("risk_rule_id", sa.String(36), sa.ForeignKey("risk_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_risk_rule_history_user_id", "risk_rule_history", ["user_id"])

    op.create_table(
        "risk_rule_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("risk_rule_id", sa.String(36), sa.ForeignKey("risk_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("rule_code", sa.String(48), nullable=False),
        sa.Column("event_status", sa.String(24), nullable=False),
        sa.Column("observed_value", sa.String(64), nullable=False),
        sa.Column("threshold_value", sa.String(64), nullable=False),
        sa.Column("supporting_trade_ids_json", sa.Text(), nullable=True),
        sa.Column("is_demo_data", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_risk_rule_events_user_id", "risk_rule_events", ["user_id"])

    op.create_table(
        "risk_alerts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("risk_rule_id", sa.String(36), sa.ForeignKey("risk_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dedupe_key", sa.String(128), nullable=False),
        sa.Column("triggered_rule", sa.String(100), nullable=False),
        sa.Column("actual_value", sa.String(64), nullable=False),
        sa.Column("configured_threshold", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="WARNING"),
        sa.Column("resolution_status", sa.String(24), nullable=False, server_default="OPEN"),
        sa.Column("supporting_trade_refs_json", sa.Text(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_demo_data", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("triggered_at", sa.DateTime(), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_user_alert_dedupe"),
    )
    op.create_index("ix_risk_alerts_user_id", "risk_alerts", ["user_id"])

    op.create_table(
        "cooldown_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("acknowledged", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
    )
    op.create_index("ix_cooldown_sessions_user_id", "cooldown_sessions", ["user_id"])

    op.create_table(
        "risk_daily_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("realized_net_pnl", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("remaining_loss_allowance", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("trades_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_consecutive_losses", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rules_breached_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("overall_status", sa.String(24), nullable=False, server_default="SAFE"),
        sa.Column("is_demo_data", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "snapshot_date", "is_demo_data", name="uq_risk_daily_snap"),
    )
    op.create_index("ix_risk_daily_snapshots_user_id", "risk_daily_snapshots", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_risk_daily_snapshots_user_id", table_name="risk_daily_snapshots")
    op.drop_table("risk_daily_snapshots")
    op.drop_index("ix_cooldown_sessions_user_id", table_name="cooldown_sessions")
    op.drop_table("cooldown_sessions")
    op.drop_index("ix_risk_alerts_user_id", table_name="risk_alerts")
    op.drop_table("risk_alerts")
    op.drop_index("ix_risk_rule_events_user_id", table_name="risk_rule_events")
    op.drop_table("risk_rule_events")
    op.drop_index("ix_risk_rule_history_user_id", table_name="risk_rule_history")
    op.drop_table("risk_rule_history")
    for col in (
        "created_at",
        "email_alerts_enabled",
        "max_total_exposure",
        "max_position_qty",
        "max_trades_per_hour",
        "is_enabled",
        "rule_name",
    ):
        op.drop_column("risk_rules", col)
