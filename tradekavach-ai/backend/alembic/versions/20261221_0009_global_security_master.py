"""Phase 13 Global Security Master & Automated Listing Discovery Tables

Revision ID: 20261221_0009
Revises: 20261219_0008
Create Date: 2026-12-21 13:20:00
"""

from alembic import op
import sqlalchemy as sa

revision = "20261221_0009"
down_revision = "20261219_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "global_securities" not in existing:
        op.create_table(
            "global_securities",
            sa.Column("security_id", sa.String(64), primary_key=True),
            sa.Column("company_name", sa.String(160), nullable=False),
            sa.Column("ticker", sa.String(32), nullable=False),
            sa.Column("exchange", sa.String(24), nullable=False),
            sa.Column("country", sa.String(48), nullable=False),
            sa.Column("currency", sa.String(8), nullable=False),
            sa.Column("isin", sa.String(24), nullable=True),
            sa.Column("figi", sa.String(24), nullable=True),
            sa.Column("sector", sa.String(64), nullable=False),
            sa.Column("listing_status", sa.String(32), nullable=False),
            sa.Column("data_availability", sa.String(24), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("exchange", "ticker", name="uq_global_sec_ex_ticker"),
        )
        op.create_index("ix_global_sec_ticker", "global_securities", ["ticker"])

    if "listing_events" not in existing:
        op.create_table(
            "listing_events",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("event_id", sa.String(80), nullable=False, unique=True),
            sa.Column("security_id", sa.String(64), nullable=False),
            sa.Column("event_type", sa.String(32), nullable=False),
            sa.Column("source_provider", sa.String(64), nullable=False),
            sa.Column("status", sa.String(32), nullable=False),
            sa.Column("payload_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("listing_events")
    op.drop_index("ix_global_sec_ticker", table_name="global_securities")
    op.drop_table("global_securities")
