"""Phase 2 TradingMirror AI schema extensions

Revision ID: 20261218_0002
Revises: 20261218_0001
Create Date: 2026-12-18 16:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "20261218_0002"
down_revision = "20261218_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trading_journals", sa.Column("setup_name", sa.String(100), nullable=True))
    op.add_column("trading_journals", sa.Column("entry_reason", sa.Text(), nullable=True))
    op.add_column("trading_journals", sa.Column("exit_reason", sa.Text(), nullable=True))
    op.add_column("trading_journals", sa.Column("observations", sa.Text(), nullable=True))
    op.add_column("trading_journals", sa.Column("updated_at", sa.DateTime(), nullable=True))

    op.create_table(
        "trade_tags",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("color", sa.String(24), nullable=False, server_default="emerald"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "name", name="uq_user_tag_name"),
    )
    op.create_index("ix_trade_tags_user_id", "trade_tags", ["user_id"])

    op.create_table(
        "trading_journal_tags",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("journal_id", sa.String(36), sa.ForeignKey("trading_journals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tag_id", sa.String(36), sa.ForeignKey("trade_tags.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("journal_id", "tag_id", name="uq_journal_tag"),
    )

    op.create_table(
        "behaviour_analysis_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=True),
        sa.Column("date_to", sa.Date(), nullable=True),
        sa.Column("is_demo_data", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("trades_analyzed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_behaviour_snapshots_user_id", "behaviour_analysis_snapshots", ["user_id"])

    op.create_table(
        "discipline_score_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", sa.String(36), sa.ForeignKey("behaviour_analysis_snapshots.id", ondelete="SET NULL"), nullable=True),
        sa.Column("date_from", sa.Date(), nullable=True),
        sa.Column("date_to", sa.Date(), nullable=True),
        sa.Column("is_demo_data", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.String(24), nullable=False, server_default="INSUFFICIENT"),
        sa.Column("components_json", sa.Text(), nullable=False),
        sa.Column("methodology_version", sa.String(32), nullable=False, server_default="DISCIPLINE_V1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_discipline_history_user_id", "discipline_score_history", ["user_id"])

    op.create_table(
        "insight_evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("insight_id", sa.String(36), sa.ForeignKey("behavioral_insights.id", ondelete="CASCADE"), nullable=False),
        sa.Column("executed_trade_id", sa.String(36), sa.ForeignKey("executed_trades.id", ondelete="SET NULL"), nullable=True),
        sa.Column("metric_name", sa.String(64), nullable=False),
        sa.Column("metric_value", sa.String(64), nullable=False),
        sa.Column("baseline_value", sa.String(64), nullable=True),
        sa.Column("detail_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_insight_evidence_user_id", "insight_evidence", ["user_id"])
    op.create_index("ix_executed_trades_user_demo_exit", "executed_trades", ["user_id", "is_demo_data", "exit_time"])


def downgrade() -> None:
    op.drop_index("ix_executed_trades_user_demo_exit", table_name="executed_trades")
    op.drop_index("ix_insight_evidence_user_id", table_name="insight_evidence")
    op.drop_table("insight_evidence")
    op.drop_index("ix_discipline_history_user_id", table_name="discipline_score_history")
    op.drop_table("discipline_score_history")
    op.drop_index("ix_behaviour_snapshots_user_id", table_name="behaviour_analysis_snapshots")
    op.drop_table("behaviour_analysis_snapshots")
    op.drop_table("trading_journal_tags")
    op.drop_index("ix_trade_tags_user_id", table_name="trade_tags")
    op.drop_table("trade_tags")
    op.drop_column("trading_journals", "updated_at")
    op.drop_column("trading_journals", "observations")
    op.drop_column("trading_journals", "exit_reason")
    op.drop_column("trading_journals", "entry_reason")
    op.drop_column("trading_journals", "setup_name")
