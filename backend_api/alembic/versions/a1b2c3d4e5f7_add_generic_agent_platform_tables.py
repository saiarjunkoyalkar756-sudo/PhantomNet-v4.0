"""add generic agent platform tables

Revision ID: a1b2c3d4e5f7
Revises: d9e0f1a2b3c4
Create Date: 2026-12-23 22:58:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from backend_api.shared.database import UUID

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f7"
down_revision: Union[str, Sequence[str], None] = "d9e0f1a2b3c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "agent_sessions",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("agent_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("metadata", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_sessions_tenant_id", "agent_sessions", ["tenant_id"])
    op.create_index("ix_agent_sessions_user_id", "agent_sessions", ["user_id"])
    op.create_index(
        "ix_agent_sessions_tenant_status_updated",
        "agent_sessions",
        ["tenant_id", "status", "updated_at"],
    )

    op.create_table(
        "task_sessions",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("agent_session_id", UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("priority", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("agent_key", sa.String(length=128), nullable=False),
        sa.Column("summary", sa.String(), nullable=False),
        sa.Column("checkpoint", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_session_id"], ["agent_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_task_sessions_tenant_id", "task_sessions", ["tenant_id"])
    op.create_index("ix_task_sessions_agent_session_id", "task_sessions", ["agent_session_id"])
    op.create_index(
        "ix_task_sessions_tenant_status_created",
        "task_sessions",
        ["tenant_id", "status", "created_at"],
    )

    op.create_table(
        "task_steps",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", UUID(as_uuid=True), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(), nullable=False),
        sa.Column("output", _json_type(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "step_order", name="uq_task_steps_task_order"),
    )
    op.create_index("ix_task_steps_tenant_id", "task_steps", ["tenant_id"])
    op.create_index("ix_task_steps_task_id", "task_steps", ["task_id"])
    op.create_index("ix_task_steps_tenant_task", "task_steps", ["tenant_id", "task_id"])

    op.create_table(
        "agent_states",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("agent_session_id", UUID(as_uuid=True), nullable=False),
        sa.Column("state_key", sa.String(length=256), nullable=False),
        sa.Column("state_value", _json_type(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_session_id"], ["agent_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "agent_session_id",
            "state_key",
            name="uq_agent_states_tenant_session_key",
        ),
    )
    op.create_index("ix_agent_states_tenant_id", "agent_states", ["tenant_id"])
    op.create_index("ix_agent_states_agent_session_id", "agent_states", ["agent_session_id"])

    op.create_table(
        "graph_nodes",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("graph_scope", sa.String(length=64), nullable=False),
        sa.Column("node_key", sa.String(length=512), nullable=False),
        sa.Column("node_type", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=512), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=True),
        sa.Column("evidence_ids", _json_type(), nullable=False),
        sa.Column("attributes", _json_type(), nullable=False),
        sa.Column("position_x", sa.Float(), nullable=True),
        sa.Column("position_y", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "graph_scope", "node_key", name="uq_graph_nodes_tenant_scope_key"),
        sa.UniqueConstraint("tenant_id", "graph_scope", "id", name="uq_graph_nodes_tenant_scope_id"),
    )
    op.create_index("ix_graph_nodes_tenant_id", "graph_nodes", ["tenant_id"])
    op.create_index(
        "ix_graph_nodes_tenant_scope_type",
        "graph_nodes",
        ["tenant_id", "graph_scope", "node_type"],
    )

    op.create_table(
        "graph_edges",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("graph_scope", sa.String(length=64), nullable=False),
        sa.Column("source_node_id", UUID(as_uuid=True), nullable=False),
        sa.Column("target_node_id", UUID(as_uuid=True), nullable=False),
        sa.Column("relation", sa.String(length=128), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("evidence_ids", _json_type(), nullable=False),
        sa.Column("attributes", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "graph_scope", "source_node_id"],
            ["graph_nodes.tenant_id", "graph_nodes.graph_scope", "graph_nodes.id"],
            ondelete="CASCADE",
            name="fk_graph_edges_source_tenant_scope",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "graph_scope", "target_node_id"],
            ["graph_nodes.tenant_id", "graph_nodes.graph_scope", "graph_nodes.id"],
            ondelete="CASCADE",
            name="fk_graph_edges_target_tenant_scope",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "graph_scope",
            "source_node_id",
            "target_node_id",
            "relation",
            name="uq_graph_edges_unique_relation",
        ),
    )
    op.create_index("ix_graph_edges_tenant_id", "graph_edges", ["tenant_id"])
    op.create_index(
        "ix_graph_edges_tenant_scope_source",
        "graph_edges",
        ["tenant_id", "graph_scope", "source_node_id"],
    )
    op.create_index(
        "ix_graph_edges_tenant_scope_target",
        "graph_edges",
        ["tenant_id", "graph_scope", "target_node_id"],
    )

    op.create_table(
        "execution_events",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("session_id", UUID(as_uuid=True), nullable=True),
        sa.Column("task_id", UUID(as_uuid=True), nullable=True),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("message", sa.String(), nullable=False),
        sa.Column("payload", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["agent_sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["task_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_execution_events_tenant_id", "execution_events", ["tenant_id"])
    op.create_index("ix_execution_events_session_id", "execution_events", ["session_id"])
    op.create_index("ix_execution_events_task_id", "execution_events", ["task_id"])
    op.create_index(
        "ix_execution_events_tenant_created",
        "execution_events",
        ["tenant_id", "created_at"],
    )

    op.create_table(
        "memory_records",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("source_session_id", UUID(as_uuid=True), nullable=True),
        sa.Column("memory_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("tags", _json_type(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_session_id"], ["agent_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_memory_records_tenant_id", "memory_records", ["tenant_id"])
    op.create_index("ix_memory_records_source_session_id", "memory_records", ["source_session_id"])
    op.create_index(
        "ix_memory_records_tenant_type_updated",
        "memory_records",
        ["tenant_id", "memory_type", "updated_at"],
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION reject_execution_events_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'execution_events are append-only and cannot be %d', lower(TG_OP)
                    USING ERRCODE = '55000';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_execution_events_immutable
            BEFORE UPDATE OR DELETE ON execution_events
            FOR EACH ROW
            EXECUTE FUNCTION reject_execution_events_mutation();
            """
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_execution_events_immutable ON execution_events;")
        op.execute("DROP FUNCTION IF EXISTS reject_execution_events_mutation();")

    op.drop_index("ix_memory_records_tenant_type_updated", table_name="memory_records")
    op.drop_index("ix_memory_records_source_session_id", table_name="memory_records")
    op.drop_index("ix_memory_records_tenant_id", table_name="memory_records")
    op.drop_table("memory_records")

    op.drop_index("ix_execution_events_tenant_created", table_name="execution_events")
    op.drop_index("ix_execution_events_task_id", table_name="execution_events")
    op.drop_index("ix_execution_events_session_id", table_name="execution_events")
    op.drop_index("ix_execution_events_tenant_id", table_name="execution_events")
    op.drop_table("execution_events")

    op.drop_index("ix_graph_edges_tenant_scope_target", table_name="graph_edges")
    op.drop_index("ix_graph_edges_tenant_scope_source", table_name="graph_edges")
    op.drop_index("ix_graph_edges_tenant_id", table_name="graph_edges")
    op.drop_table("graph_edges")

    op.drop_index("ix_graph_nodes_tenant_scope_type", table_name="graph_nodes")
    op.drop_index("ix_graph_nodes_tenant_id", table_name="graph_nodes")
    op.drop_table("graph_nodes")

    op.drop_index("ix_agent_states_agent_session_id", table_name="agent_states")
    op.drop_index("ix_agent_states_tenant_id", table_name="agent_states")
    op.drop_table("agent_states")

    op.drop_index("ix_task_steps_tenant_task", table_name="task_steps")
    op.drop_index("ix_task_steps_task_id", table_name="task_steps")
    op.drop_index("ix_task_steps_tenant_id", table_name="task_steps")
    op.drop_table("task_steps")

    op.drop_index("ix_task_sessions_tenant_status_created", table_name="task_sessions")
    op.drop_index("ix_task_sessions_agent_session_id", table_name="task_sessions")
    op.drop_index("ix_task_sessions_tenant_id", table_name="task_sessions")
    op.drop_table("task_sessions")

    op.drop_index("ix_agent_sessions_tenant_status_updated", table_name="agent_sessions")
    op.drop_index("ix_agent_sessions_user_id", table_name="agent_sessions")
    op.drop_index("ix_agent_sessions_tenant_id", table_name="agent_sessions")
    op.drop_table("agent_sessions")
