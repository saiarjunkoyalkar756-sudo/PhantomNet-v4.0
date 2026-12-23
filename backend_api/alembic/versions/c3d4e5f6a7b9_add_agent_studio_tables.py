"""add agent studio tables

Revision ID: c3d4e5f6a7b9
Revises: b2c3d4e5f6a8
Create Date: 2026-12-24 00:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from backend_api.shared.database import UUID

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b9"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "agent_definitions",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("tags", _json_type(), nullable=False),
        sa.Column("system_instructions", sa.String(), nullable=False),
        sa.Column("model_provider", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("configuration", _json_type(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_agent_definitions_tenant_id"),
    )
    op.create_index("ix_agent_definitions_tenant_id", "agent_definitions", ["tenant_id"])
    op.create_index("ix_agent_definitions_tenant_status", "agent_definitions", ["tenant_id", "status"])

    op.create_table(
        "agent_versions",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("agent_id", UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", _json_type(), nullable=False),
        sa.Column("change_summary", sa.String(length=512), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "agent_id"],
            ["agent_definitions.tenant_id", "agent_definitions.id"],
            ondelete="CASCADE",
            name="fk_agent_versions_tenant_agent",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("agent_id", "version_number", name="uq_agent_versions_number"),
    )
    op.create_index("ix_agent_versions_tenant_id", "agent_versions", ["tenant_id"])
    op.create_index("ix_agent_versions_tenant_agent", "agent_versions", ["tenant_id", "agent_id"])

    op.create_table(
        "agent_templates",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column("configuration", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_templates_tenant_id", "agent_templates", ["tenant_id"])
    op.create_index("ix_agent_templates_tenant_category", "agent_templates", ["tenant_id", "category"])

    op.create_table(
        "agent_conversations",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("agent_id", UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "agent_id"],
            ["agent_definitions.tenant_id", "agent_definitions.id"],
            ondelete="CASCADE",
            name="fk_agent_conversations_tenant_agent",
        ),
        sa.ForeignKeyConstraint(["session_id"], ["agent_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_agent_conversations_tenant_id"),
    )
    op.create_index("ix_agent_conversations_tenant_id", "agent_conversations", ["tenant_id"])
    op.create_index("ix_agent_conversations_session_id", "agent_conversations", ["session_id"])
    op.create_index("ix_agent_conversations_tenant_updated", "agent_conversations", ["tenant_id", "updated_at"])

    op.create_table(
        "agent_messages",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("metadata", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "conversation_id"],
            ["agent_conversations.tenant_id", "agent_conversations.id"],
            ondelete="CASCADE",
            name="fk_agent_messages_tenant_conv",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_messages_tenant_id", "agent_messages", ["tenant_id"])
    op.create_index("ix_agent_messages_conv_created", "agent_messages", ["conversation_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_agent_messages_conv_created", table_name="agent_messages")
    op.drop_index("ix_agent_messages_tenant_id", table_name="agent_messages")
    op.drop_table("agent_messages")

    op.drop_index("ix_agent_conversations_tenant_updated", table_name="agent_conversations")
    op.drop_index("ix_agent_conversations_session_id", table_name="agent_conversations")
    op.drop_index("ix_agent_conversations_tenant_id", table_name="agent_conversations")
    op.drop_table("agent_conversations")

    op.drop_index("ix_agent_templates_tenant_category", table_name="agent_templates")
    op.drop_index("ix_agent_templates_tenant_id", table_name="agent_templates")
    op.drop_table("agent_templates")

    op.drop_index("ix_agent_versions_tenant_agent", table_name="agent_versions")
    op.drop_index("ix_agent_versions_tenant_id", table_name="agent_versions")
    op.drop_table("agent_versions")

    op.drop_index("ix_agent_definitions_tenant_status", table_name="agent_definitions")
    op.drop_index("ix_agent_definitions_tenant_id", table_name="agent_definitions")
    op.drop_table("agent_definitions")
