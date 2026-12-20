"""Phase 12 Multi-Market Automated ML Pipeline & Champion/Challenger Registry

Revision ID: 20261219_0008
Revises: 20261219_0007
Create Date: 2026-12-19 15:10:00
"""

from alembic import op
import sqlalchemy as sa

revision = "20261219_0008"
down_revision = "20261219_0007"
branch_labels = None
depends_on = None


def _existing_cols(inspector, table_name: str) -> set[str]:
    return {col["name"] for col in inspector.get_columns(table_name)}


def _existing_indexes(inspector, table_name: str) -> set[str]:
    return {idx["name"] for idx in inspector.get_indexes(table_name)}


def _add_multi_market_columns(inspector, table_name: str) -> None:
    cols = _existing_cols(inspector, table_name)
    specs = [
        ("market_region", sa.String(16), "GLOBAL"),
        ("exchange", sa.String(16), "NASDAQ"),
        ("timezone", sa.String(32), "UTC"),
        ("currency", sa.String(8), "USD"),
        ("data_source", sa.String(24), "SYNTHETIC"),
    ]
    for name, typ, default in specs:
        if name not in cols:
            op.add_column(table_name, sa.Column(name, typ, nullable=False, server_default=default))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    _add_multi_market_columns(inspector, "market_datasets")
    if "ix_market_datasets_region" not in _existing_indexes(inspector, "market_datasets"):
        op.create_index("ix_market_datasets_region", "market_datasets", ["market_region"])

    _add_multi_market_columns(inspector, "ml_training_runs")
    if "ix_ml_training_runs_region" not in _existing_indexes(inspector, "ml_training_runs"):
        op.create_index("ix_ml_training_runs_region", "ml_training_runs", ["market_region"])

    _add_multi_market_columns(inspector, "ml_model_versions")
    mv_cols = _existing_cols(inspector, "ml_model_versions")
    if "is_champion" not in mv_cols:
        op.add_column("ml_model_versions", sa.Column("is_champion", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "artifact_path" not in mv_cols:
        op.add_column("ml_model_versions", sa.Column("artifact_path", sa.String(512), nullable=True))
    if "artifact_sha256" not in mv_cols:
        op.add_column("ml_model_versions", sa.Column("artifact_sha256", sa.String(64), nullable=True))
    if "parent_version_id" not in mv_cols:
        op.add_column("ml_model_versions", sa.Column("parent_version_id", sa.String(36), nullable=True))
    if "ix_ml_model_versions_region" not in _existing_indexes(inspector, "ml_model_versions"):
        op.create_index("ix_ml_model_versions_region", "ml_model_versions", ["market_region"])

    if "market_bars" not in set(inspector.get_table_names()):
        op.create_table(
            "market_bars",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("market_region", sa.String(16), nullable=False),
            sa.Column("exchange", sa.String(16), nullable=False),
            sa.Column("timezone", sa.String(32), nullable=False),
            sa.Column("currency", sa.String(8), nullable=False),
            sa.Column("data_source", sa.String(24), nullable=False),
            sa.Column("symbol", sa.String(24), nullable=False),
            sa.Column("timeframe", sa.String(12), nullable=False),
            sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
            sa.Column("open", sa.Numeric(18, 6), nullable=False),
            sa.Column("high", sa.Numeric(18, 6), nullable=False),
            sa.Column("low", sa.Numeric(18, 6), nullable=False),
            sa.Column("close", sa.Numeric(18, 6), nullable=False),
            sa.Column("volume", sa.Numeric(20, 4), nullable=False, server_default="0"),
            sa.Column("provider_name", sa.String(64), nullable=False),
            sa.Column("ingested_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint(
                "market_region",
                "symbol",
                "timeframe",
                "timestamp",
                "data_source",
                name="uq_market_bar_key",
            ),
        )
        op.create_index("ix_market_bars_region_sym_ts", "market_bars", ["market_region", "symbol", "timestamp"])


def downgrade() -> None:
    op.drop_index("ix_market_bars_region_sym_ts", table_name="market_bars")
    op.drop_table("market_bars")

    op.drop_index("ix_ml_model_versions_region", table_name="ml_model_versions")
    for col in ("parent_version_id", "artifact_sha256", "artifact_path", "is_champion", "data_source", "currency", "timezone", "exchange", "market_region"):
        op.drop_column("ml_model_versions", col)

    op.drop_index("ix_ml_training_runs_region", table_name="ml_training_runs")
    for col in ("data_source", "currency", "timezone", "exchange", "market_region"):
        op.drop_column("ml_training_runs", col)

    op.drop_index("ix_market_datasets_region", table_name="market_datasets")
    for col in ("data_source", "currency", "timezone", "exchange", "market_region"):
        op.drop_column("market_datasets", col)
