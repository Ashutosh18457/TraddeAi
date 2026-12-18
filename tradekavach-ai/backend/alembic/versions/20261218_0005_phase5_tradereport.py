"""Phase 5 TradeReport AI tables

Revision ID: 20261218_0005
Revises: 20261218_0004
Create Date: 2026-12-18 16:45:00
"""
from alembic import op
import sqlalchemy as sa

revision = "20261218_0005"
down_revision = "20261218_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "generated_reports",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_type", sa.String(24), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("is_demo_data", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(24), nullable=False, server_default="COMPLETED"),
        sa.Column("calculation_version", sa.String(40), nullable=False, server_default="TRADEREPORT_V1"),
        sa.Column("ai_provider", sa.String(40), nullable=False, server_default="DETERMINISTIC_ENGINE"),
        sa.Column("ai_model", sa.String(64), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_gen_reports_user_period", "generated_reports", ["user_id", "period_start", "period_end"])

    op.create_table(
        "report_sections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("generated_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_key", sa.String(40), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("content_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_report_sections_report_id", "report_sections", ["report_id"])

    op.create_table(
        "report_insights",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("generated_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("headline", sa.String(200), nullable=False),
        sa.Column("narrative", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False, server_default="DETERMINISTIC_ENGINE"),
        sa.Column("model_name", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_report_insights_report_id", "report_insights", ["report_id"])

    op.create_table(
        "performance_score_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("generated_reports.id", ondelete="SET NULL"), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("is_demo_data", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("overall_score", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.String(24), nullable=False, server_default="INSUFFICIENT"),
        sa.Column("components_json", sa.Text(), nullable=False),
        sa.Column("methodology_version", sa.String(32), nullable=False, server_default="SCORECARD_V1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_perf_score_user_id", "performance_score_history", ["user_id"])

    op.create_table(
        "report_generation_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("generated_reports.id", ondelete="SET NULL"), nullable=True),
        sa.Column("job_type", sa.String(24), nullable=False),
        sa.Column("dedupe_key", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="QUEUED"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_report_job_dedupe"),
    )
    op.create_index("ix_report_jobs_user_id", "report_generation_jobs", ["user_id"])

    op.create_table(
        "report_export_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("generated_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("export_format", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_report_export_user_id", "report_export_history", ["user_id"])

    op.create_table(
        "report_schedules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("daily_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("weekly_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("monthly_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("email_delivery_consented", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("report_schedules")
    op.drop_index("ix_report_export_user_id", table_name="report_export_history")
    op.drop_table("report_export_history")
    op.drop_index("ix_report_jobs_user_id", table_name="report_generation_jobs")
    op.drop_table("report_generation_jobs")
    op.drop_index("ix_perf_score_user_id", table_name="performance_score_history")
    op.drop_table("performance_score_history")
    op.drop_index("ix_report_insights_report_id", table_name="report_insights")
    op.drop_table("report_insights")
    op.drop_index("ix_report_sections_report_id", table_name="report_sections")
    op.drop_table("report_sections")
    op.drop_index("ix_gen_reports_user_period", table_name="generated_reports")
    op.drop_table("generated_reports")
