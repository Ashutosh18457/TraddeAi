"""Phase 4 OptionLens AI tables

Revision ID: 20261218_0004
Revises: 20261218_0003
Create Date: 2026-12-18 16:30:00
"""
from alembic import op
import sqlalchemy as sa

revision = "20261218_0004"
down_revision = "20261218_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "option_analysis_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_type", sa.String(32), nullable=False),
        sa.Column("underlying_symbol", sa.String(48), nullable=False, server_default="MANUAL"),
        sa.Column("inputs_json", sa.Text(), nullable=False),
        sa.Column("results_json", sa.Text(), nullable=False),
        sa.Column("model_version", sa.String(40), nullable=False, server_default="BLACK_SCHOLES_EUR_V1"),
        sa.Column("data_source", sa.String(32), nullable=False, server_default="MANUAL_INPUT"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_opt_analysis_user_id", "option_analysis_sessions", ["user_id"])

    op.create_table(
        "option_strategy_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("strategy_code", sa.String(48), nullable=False),
        sa.Column("underlying_symbol", sa.String(48), nullable=False, server_default="MANUAL"),
        sa.Column("legs_json", sa.Text(), nullable=False),
        sa.Column("summary_json", sa.Text(), nullable=False),
        sa.Column("model_version", sa.String(40), nullable=False, server_default="PAYOFF_DEC_V1"),
        sa.Column("data_source", sa.String(32), nullable=False, server_default="MANUAL_INPUT"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_opt_strategy_user_id", "option_strategy_sessions", ["user_id"])

    op.create_table(
        "option_scenario_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("underlying_symbol", sa.String(48), nullable=False, server_default="MANUAL"),
        sa.Column("base_inputs_json", sa.Text(), nullable=False),
        sa.Column("scenarios_json", sa.Text(), nullable=False),
        sa.Column("model_version", sa.String(40), nullable=False, server_default="SCENARIO_BS_V1"),
        sa.Column("data_source", sa.String(32), nullable=False, server_default="HYPOTHETICAL_SIMULATION"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_opt_scenario_user_id", "option_scenario_results", ["user_id"])

    op.create_table(
        "option_market_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("underlying_symbol", sa.String(48), nullable=False),
        sa.Column("spot_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("strike_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("implied_volatility", sa.Numeric(10, 6), nullable=False),
        sa.Column("data_source", sa.String(32), nullable=False, server_default="MANUAL_INPUT"),
        sa.Column("observed_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_opt_mkt_user_sym", "option_market_snapshots", ["user_id", "underlying_symbol"])

    op.create_table(
        "option_calculation_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("inputs_json", sa.Text(), nullable=False),
        sa.Column("outputs_json", sa.Text(), nullable=False),
        sa.Column("model_version", sa.String(40), nullable=False, server_default="OPTIONLENS_V1"),
        sa.Column("data_source", sa.String(32), nullable=False, server_default="MANUAL_INPUT"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_opt_history_user_cat", "option_calculation_history", ["user_id", "category"])


def downgrade() -> None:
    op.drop_index("ix_opt_history_user_cat", table_name="option_calculation_history")
    op.drop_table("option_calculation_history")
    op.drop_index("ix_opt_mkt_user_sym", table_name="option_market_snapshots")
    op.drop_table("option_market_snapshots")
    op.drop_index("ix_opt_scenario_user_id", table_name="option_scenario_results")
    op.drop_table("option_scenario_results")
    op.drop_index("ix_opt_strategy_user_id", table_name="option_strategy_sessions")
    op.drop_table("option_strategy_sessions")
    op.drop_index("ix_opt_analysis_user_id", table_name="option_analysis_sessions")
    op.drop_table("option_analysis_sessions")
