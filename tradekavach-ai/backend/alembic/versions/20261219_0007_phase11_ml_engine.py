"""Phase 11 ML Prediction Engine persistence tables

Revision ID: 20261219_0007
Revises: 20261218_0006
Create Date: 2026-12-19 13:35:00
"""
from alembic import op
import sqlalchemy as sa

revision = "20261219_0007"
down_revision = "20261218_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market_datasets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symbol", sa.String(24), nullable=False),
        sa.Column("timeframe", sa.String(12), nullable=False),
        sa.Column("source_name", sa.String(64), nullable=False),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "symbol", "timeframe", "source_type", name="uq_user_sym_tf_source"),
    )
    op.create_index("ix_market_datasets_user_id", "market_datasets", ["user_id"])
    op.create_index("ix_market_datasets_symbol", "market_datasets", ["symbol"])

    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_id", sa.String(36), sa.ForeignKey("market_datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.String(80), nullable=False, unique=True),
        sa.Column("checksum_sha256", sa.String(64), nullable=False),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("first_timestamp", sa.String(64), nullable=False),
        sa.Column("last_timestamp", sa.String(64), nullable=False),
        sa.Column("missing_candle_count", sa.Integer(), nullable=False),
        sa.Column("corporate_action_adjusted", sa.Boolean(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_dataset_versions_user_id", "dataset_versions", ["user_id"])

    op.create_table(
        "ml_training_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_version_id", sa.String(36), sa.ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("symbol", sa.String(24), nullable=False),
        sa.Column("timeframe", sa.String(12), nullable=False),
        sa.Column("model_name", sa.String(32), nullable=False),
        sa.Column("feature_set", sa.String(24), nullable=False),
        sa.Column("calibration_method", sa.String(24), nullable=False),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("config_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ml_training_runs_user_id", "ml_training_runs", ["user_id"])

    op.create_table(
        "ml_model_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("training_run_id", sa.String(36), sa.ForeignKey("ml_training_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_version", sa.String(96), nullable=False),
        sa.Column("symbol", sa.String(24), nullable=False),
        sa.Column("timeframe", sa.String(12), nullable=False),
        sa.Column("model_name", sa.String(32), nullable=False),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("readiness_status", sa.String(24), nullable=False),
        sa.Column("is_production_ready", sa.Boolean(), nullable=False),
        sa.Column("blockers_json", sa.Text(), nullable=False),
        sa.Column("feature_importance_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ml_model_versions_user_id", "ml_model_versions", ["user_id"])

    op.create_table(
        "ml_validation_metrics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_version_id", sa.String(36), sa.ForeignKey("ml_model_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("oos_rows", sa.Integer(), nullable=False),
        sa.Column("overall_accuracy", sa.Numeric(10, 6), nullable=False),
        sa.Column("overall_log_loss", sa.Numeric(10, 6), nullable=False),
        sa.Column("raw_brier_score", sa.Numeric(10, 6), nullable=True),
        sa.Column("calibrated_brier_score", sa.Numeric(10, 6), nullable=True),
        sa.Column("calibrated_ece", sa.Numeric(10, 6), nullable=True),
        sa.Column("all_leakage_checks_passed", sa.Boolean(), nullable=False),
        sa.Column("folds_json", sa.Text(), nullable=False),
        sa.Column("calibration_json", sa.Text(), nullable=False),
        sa.Column("regime_performance_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ml_validation_metrics_user_id", "ml_validation_metrics", ["user_id"])

    op.create_table(
        "ml_predictions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symbol", sa.String(24), nullable=False),
        sa.Column("timeframe", sa.String(12), nullable=False),
        sa.Column("signal", sa.String(16), nullable=False),
        sa.Column("probability_up", sa.Numeric(10, 6), nullable=False),
        sa.Column("rf_probability_up", sa.Numeric(10, 6), nullable=False),
        sa.Column("xgb_probability_up", sa.Numeric(10, 6), nullable=False),
        sa.Column("market_regime", sa.String(32), nullable=False),
        sa.Column("confidence_level", sa.String(32), nullable=False),
        sa.Column("data_quality_status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ml_predictions_user_id", "ml_predictions", ["user_id"])

    op.create_table(
        "ml_prediction_explanations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("prediction_id", sa.String(36), sa.ForeignKey("ml_predictions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("explanations_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ml_prediction_explanations_user_id", "ml_prediction_explanations", ["user_id"])

    op.create_table(
        "paper_trades",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("prediction_id", sa.String(36), sa.ForeignKey("ml_predictions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("symbol", sa.String(24), nullable=False),
        sa.Column("side", sa.String(8), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("entry_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("exit_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("entry_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("exit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("realized_pnl", sa.Numeric(18, 4), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("signal_source", sa.String(48), nullable=False),
        sa.Column("entry_time", sa.DateTime(), nullable=False),
        sa.Column("exit_time", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_paper_trades_user_id", "paper_trades", ["user_id"])

    op.create_table(
        "ml_performance_metrics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_version_id", sa.String(36), sa.ForeignKey("ml_model_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("metric_scope", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("metrics_json", sa.Text(), nullable=False),
        sa.Column("alerts_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ml_performance_metrics_user_id", "ml_performance_metrics", ["user_id"])


def downgrade() -> None:
    for table in (
        "ml_performance_metrics",
        "paper_trades",
        "ml_prediction_explanations",
        "ml_predictions",
        "ml_validation_metrics",
        "ml_model_versions",
        "ml_training_runs",
        "dataset_versions",
        "market_datasets",
    ):
        op.drop_table(table)
