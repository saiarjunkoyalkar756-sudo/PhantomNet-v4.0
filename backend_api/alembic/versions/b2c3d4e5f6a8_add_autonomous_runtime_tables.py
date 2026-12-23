"""add autonomous runtime tables

Revision ID: b2c3d4e5f6a8
Revises: a1b2c3d4e5f7
Create Date: 2026-12-23 23:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from backend_api.shared.database import UUID

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a8"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "agent_intents",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", UUID(as_uuid=True), nullable=False),
        sa.Column("parent_intent_id", UUID(as_uuid=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=256), nullable=False),
        sa.Column("intent_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("objective", sa.String(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("depends_on", _json_type(), nullable=False),
        sa.Column("input_payload", _json_type(), nullable=False),
        sa.Column("output_payload", _json_type(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_intent_id"], ["agent_intents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "task_id", "idempotency_key", name="uq_agent_intents_idempotency"),
    )
    op.create_index("ix_agent_intents_tenant_id", "agent_intents", ["tenant_id"])
    op.create_index("ix_agent_intents_task_id", "agent_intents", ["task_id"])
    op.create_index("ix_agent_intents_tenant_task_status", "agent_intents", ["tenant_id", "task_id", "status"])
    op.create_index("ix_agent_intents_claim_order", "agent_intents", ["status", "priority", "created_at"])

    op.create_table(
        "worker_leases",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("intent_id", UUID(as_uuid=True), nullable=False),
        sa.Column("worker_id", sa.String(length=128), nullable=False),
        sa.Column("lease_token", sa.String(length=128), nullable=False),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["intent_id"], ["agent_intents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("intent_id", name="uq_worker_leases_intent"),
    )
    op.create_index("ix_worker_leases_tenant_id", "worker_leases", ["tenant_id"])
    op.create_index("ix_worker_leases_worker_id", "worker_leases", ["worker_id"])
    op.create_index("ix_worker_leases_expires_at", "worker_leases", ["expires_at"])

    op.create_table(
        "task_checkpoints",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("task_status", sa.String(length=32), nullable=False),
        sa.Column("state_snapshot", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "sequence_no", name="uq_task_checkpoints_seq"),
    )
    op.create_index("ix_task_checkpoints_tenant_id", "task_checkpoints", ["tenant_id"])
    op.create_index("ix_task_checkpoints_task_id", "task_checkpoints", ["task_id"])
    op.create_index("ix_task_checkpoints_tenant_task", "task_checkpoints", ["tenant_id", "task_id"])

    op.create_table(
        "graph_anchors",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("execution_scope", sa.String(length=64), nullable=False),
        sa.Column("execution_node_id", UUID(as_uuid=True), nullable=False),
        sa.Column("context_scope", sa.String(length=64), nullable=False),
        sa.Column("context_node_id", UUID(as_uuid=True), nullable=False),
        sa.Column("anchor_type", sa.String(length=64), nullable=False),
        sa.Column("provenance_note", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "execution_scope", "execution_node_id"],
            ["graph_nodes.tenant_id", "graph_nodes.graph_scope", "graph_nodes.id"],
            ondelete="CASCADE",
            name="fk_graph_anchors_exec_node",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "context_scope", "context_node_id"],
            ["graph_nodes.tenant_id", "graph_nodes.graph_scope", "graph_nodes.id"],
            ondelete="CASCADE",
            name="fk_graph_anchors_ctx_node",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "execution_node_id",
            "context_node_id",
            "anchor_type",
            name="uq_graph_anchors_pair",
        ),
    )
    op.create_index("ix_graph_anchors_tenant_id", "graph_anchors", ["tenant_id"])

    op.create_table(
        "human_interactions",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", UUID(as_uuid=True), nullable=False),
        sa.Column("interaction_type", sa.String(length=32), nullable=False),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column("options", _json_type(), nullable=False),
        sa.Column("response_text", sa.String(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("responded_by", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_human_interactions_tenant_id", "human_interactions", ["tenant_id"])
    op.create_index("ix_human_interactions_task_id", "human_interactions", ["task_id"])
    op.create_index(
        "ix_human_interactions_tenant_task_status",
        "human_interactions",
        ["tenant_id", "task_id", "status"],
    )

    op.create_table(
        "provider_usage",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", UUID(as_uuid=True), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_provider_usage_tenant_id", "provider_usage", ["tenant_id"])
    op.create_index("ix_provider_usage_task_id", "provider_usage", ["task_id"])
    op.create_index("ix_provider_usage_tenant_created", "provider_usage", ["tenant_id", "created_at"])

    op.create_table(
        "tool_executions",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", UUID(as_uuid=True), nullable=True),
        sa.Column("intent_id", UUID(as_uuid=True), nullable=True),
        sa.Column("tool_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("input_payload", _json_type(), nullable=False),
        sa.Column("output_payload", _json_type(), nullable=False),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task_sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["intent_id"], ["agent_intents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tool_executions_tenant_id", "tool_executions", ["tenant_id"])
    op.create_index("ix_tool_executions_task_id", "tool_executions", ["task_id"])
    op.create_index("ix_tool_executions_tool_id", "tool_executions", ["tool_id"])
    op.create_index("ix_tool_executions_tenant_task", "tool_executions", ["tenant_id", "task_id"])


def downgrade() -> None:
    op.drop_index("ix_tool_executions_tenant_task", table_name="tool_executions")
    op.drop_index("ix_tool_executions_tool_id", table_name="tool_executions")
    op.drop_index("ix_tool_executions_task_id", table_name="tool_executions")
    op.drop_index("ix_tool_executions_tenant_id", table_name="tool_executions")
    op.drop_table("tool_executions")

    op.drop_index("ix_provider_usage_tenant_created", table_name="provider_usage")
    op.drop_index("ix_provider_usage_task_id", table_name="provider_usage")
    op.drop_index("ix_provider_usage_tenant_id", table_name="provider_usage")
    op.drop_table("provider_usage")

    op.drop_index("ix_human_interactions_tenant_task_status", table_name="human_interactions")
    op.drop_index("ix_human_interactions_task_id", table_name="human_interactions")
    op.drop_index("ix_human_interactions_tenant_id", table_name="human_interactions")
    op.drop_table("human_interactions")

    op.drop_index("ix_graph_anchors_tenant_id", table_name="graph_anchors")
    op.drop_table("graph_anchors")

    op.drop_index("ix_task_checkpoints_tenant_task", table_name="task_checkpoints")
    op.drop_index("ix_task_checkpoints_task_id", table_name="task_checkpoints")
    op.drop_index("ix_task_checkpoints_tenant_id", table_name="task_checkpoints")
    op.drop_table("task_checkpoints")

    op.drop_index("ix_worker_leases_expires_at", table_name="worker_leases")
    op.drop_index("ix_worker_leases_worker_id", table_name="worker_leases")
    op.drop_index("ix_worker_leases_tenant_id", table_name="worker_leases")
    op.drop_table("worker_leases")

    op.drop_index("ix_agent_intents_claim_order", table_name="agent_intents")
    op.drop_index("ix_agent_intents_tenant_task_status", table_name="agent_intents")
    op.drop_index("ix_agent_intents_task_id", table_name="agent_intents")
    op.drop_index("ix_agent_intents_tenant_id", table_name="agent_intents")
    op.drop_table("agent_intents")
