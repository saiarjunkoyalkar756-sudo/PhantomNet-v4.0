"""Add gateway auth/middleware tables, tenants.is_active, and seed default tenant.

Revision ID: d4e5f6a7b8c0
Revises: c3d4e5f6a7b9
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c0"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_TENANT_ID = "00000000-0000-0000-0000-000000000001"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "tenants" in existing_tables:
        tenant_cols = {c["name"] for c in inspector.get_columns("tenants")}
        if "is_active" not in tenant_cols:
            op.add_column(
                "tenants",
                sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            )
        # Seed default tenant idempotently so fresh /api/auth/register satisfies users.tenant_id FK.
        if bind.dialect.name == "postgresql":
            bind.execute(
                sa.text(
                    "INSERT INTO tenants (id, name, is_active) VALUES (:id, :name, :active) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": DEFAULT_TENANT_ID, "name": "default", "active": True},
            )
        else:
            bind.execute(
                sa.text(
                    "INSERT OR IGNORE INTO tenants (id, name, is_active) VALUES (:id, :name, :active)"
                ),
                {"id": DEFAULT_TENANT_ID, "name": "default", "active": True},
            )

    if "blacklisted_ips" not in existing_tables:
        op.create_table(
            "blacklisted_ips",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("ip_address", sa.String(), nullable=True),
            sa.Column("reason", sa.String(), nullable=True),
            sa.Column("timestamp", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_blacklisted_ips_id", "blacklisted_ips", ["id"], unique=False)
        op.create_index("ix_blacklisted_ips_ip_address", "blacklisted_ips", ["ip_address"], unique=True)

    if "session_tokens" not in existing_tables:
        op.create_table(
            "session_tokens",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("jti", sa.String(), nullable=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("is_valid", sa.Boolean(), nullable=True, server_default=sa.true()),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("ip", sa.String(), nullable=True),
            sa.Column("user_agent", sa.String(), nullable=True),
            sa.Column("device_fingerprint", sa.String(), nullable=True),
            sa.Column("anomaly_score", sa.Float(), nullable=True),
            sa.Column("city", sa.String(), nullable=True),
            sa.Column("region", sa.String(), nullable=True),
            sa.Column("country", sa.String(), nullable=True),
            sa.Column("latitude", sa.Float(), nullable=True),
            sa.Column("longitude", sa.Float(), nullable=True),
        )
        op.create_index("ix_session_tokens_id", "session_tokens", ["id"], unique=False)
        op.create_index("ix_session_tokens_jti", "session_tokens", ["jti"], unique=True)

    if "password_reset_tokens" not in existing_tables:
        op.create_table(
            "password_reset_tokens",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("token_id", sa.String(), nullable=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("issued_at", sa.DateTime(), nullable=True),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("used_at", sa.DateTime(), nullable=True),
            sa.Column("ip_request", sa.String(), nullable=True),
            sa.Column("ip_use", sa.String(), nullable=True),
        )
        op.create_index("ix_password_reset_tokens_id", "password_reset_tokens", ["id"], unique=False)
        op.create_index("ix_password_reset_tokens_token_id", "password_reset_tokens", ["token_id"], unique=True)

    if "recovery_codes" not in existing_tables:
        op.create_table(
            "recovery_codes",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("code_hash", sa.String(), nullable=False),
            sa.Column("used_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_recovery_codes_id", "recovery_codes", ["id"], unique=False)

    if "attack_logs" not in existing_tables:
        op.create_table(
            "attack_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("timestamp", sa.DateTime(), nullable=True),
            sa.Column("ip", sa.String(), nullable=True),
            sa.Column("port", sa.Integer(), nullable=True),
            sa.Column("data", sa.String(), nullable=True),
            sa.Column("attack_type", sa.String(), nullable=True),
            sa.Column("confidence_score", sa.Float(), nullable=True),
            sa.Column("is_anomaly", sa.Boolean(), nullable=True, server_default=sa.false()),
            sa.Column("anomaly_score", sa.Float(), nullable=True),
            sa.Column("is_verified_threat", sa.Boolean(), nullable=True, server_default=sa.false()),
            sa.Column("is_blacklisted", sa.Boolean(), nullable=True, server_default=sa.false()),
        )
        op.create_index("ix_attack_logs_id", "attack_logs", ["id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for table_name in ("attack_logs", "recovery_codes", "password_reset_tokens", "session_tokens", "blacklisted_ips"):
        if table_name in existing_tables:
            op.drop_table(table_name)

    if "tenants" in existing_tables:
        tenant_cols = {c["name"] for c in inspector.get_columns("tenants")}
        if "is_active" in tenant_cols:
            op.drop_column("tenants", "is_active")
