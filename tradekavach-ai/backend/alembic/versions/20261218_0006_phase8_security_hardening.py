"""Phase 8 Security Hardening columns

Revision ID: 20261218_0006
Revises: 20261218_0005
Create Date: 2026-12-18 17:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "20261218_0006"
down_revision = "20261218_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("users", sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("users", sa.Column("mfa_secret_enc", sa.Text(), nullable=True))
    op.add_column("user_sessions", sa.Column("ip_address", sa.String(64), nullable=True))
    op.add_column("user_sessions", sa.Column("user_agent", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("user_sessions", "user_agent")
    op.drop_column("user_sessions", "ip_address")
    op.drop_column("users", "mfa_secret_enc")
    op.drop_column("users", "mfa_enabled")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_login_attempts")
    op.drop_column("users", "email_verified")
