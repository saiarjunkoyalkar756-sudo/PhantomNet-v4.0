"""Dual Graph Sync helper: populates Context Graph, Execution Graph, and provenance GraphAnchors."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import (
    AgentIntentRow,
    GraphAnchorRow,
    GraphEdgeRow,
    GraphNodeRow,
    TaskSessionRow,
)


CONTEXT_SCOPE = "context"
EXECUTION_SCOPE = "execution"


async def _upsert_node(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    graph_scope: str,
    node_key: str,
    node_type: str,
    label: str,
    attributes: dict | None = None,
) -> GraphNodeRow:
    existing = (
        await session.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == graph_scope,
                GraphNodeRow.node_key == node_key,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.label = label
        existing.attributes = {**(existing.attributes or {}), **(attributes or {})}
        return existing
    row = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=graph_scope,
        node_key=node_key,
        node_type=node_type,
        label=label,
        evidence_ids=[],
        attributes=dict(attributes or {}),
    )
    session.add(row)
    await session.flush()
    return row


async def _ensure_edge(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    graph_scope: str,
    source_node_id: UUID,
    target_node_id: UUID,
    relation: str,
) -> None:
    existing = (
        await session.execute(
            select(GraphEdgeRow.id).where(
                GraphEdgeRow.tenant_id == tenant_id,
                GraphEdgeRow.graph_scope == graph_scope,
                GraphEdgeRow.source_node_id == source_node_id,
                GraphEdgeRow.target_node_id == target_node_id,
                GraphEdgeRow.relation == relation,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(
            GraphEdgeRow(
                tenant_id=tenant_id,
                graph_scope=graph_scope,
                source_node_id=source_node_id,
                target_node_id=target_node_id,
                relation=relation,
                weight=1.0,
                risk_score=0,
                evidence_ids=[],
                attributes={},
            )
        )
        await session.flush()


async def sync_task_to_dual_graphs(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    task: TaskSessionRow,
    intents: list[AgentIntentRow],
) -> None:
    """Project task goal, intents, and results into Execution Graph with Context Graph anchor."""
    ctx_node = await _upsert_node(
        session,
        tenant_id=tenant_id,
        graph_scope=CONTEXT_SCOPE,
        node_key=f"project-task:{task.id}",
        node_type="document",
        label=f"Source: {task.title[:80]}",
        attributes={"task_id": str(task.id)},
    )
    goal_node = await _upsert_node(
        session,
        tenant_id=tenant_id,
        graph_scope=EXECUTION_SCOPE,
        node_key=f"goal:{task.id}",
        node_type="goal",
        label=task.title,
        attributes={"status": task.status, "progress": task.progress},
    )

    # Ensure provenance anchor between execution goal and context source entity
    anchor_exists = (
        await session.execute(
            select(GraphAnchorRow.id).where(
                GraphAnchorRow.tenant_id == tenant_id,
                GraphAnchorRow.execution_node_id == goal_node.id,
                GraphAnchorRow.context_node_id == ctx_node.id,
                GraphAnchorRow.anchor_type == "derived_from",
            )
        )
    ).scalar_one_or_none()
    if anchor_exists is None:
        session.add(
            GraphAnchorRow(
                tenant_id=tenant_id,
                execution_scope=EXECUTION_SCOPE,
                execution_node_id=goal_node.id,
                context_scope=CONTEXT_SCOPE,
                context_node_id=ctx_node.id,
                anchor_type="derived_from",
                provenance_note="Execution goal anchored to source context node.",
            )
        )
        await session.flush()

    for intent in intents:
        i_node = await _upsert_node(
            session,
            tenant_id=tenant_id,
            graph_scope=EXECUTION_SCOPE,
            node_key=f"intent:{intent.id}",
            node_type="intent",
            label=intent.title,
            attributes={"status": intent.status, "intent_type": intent.intent_type, "attempts": intent.attempts},
        )
        await _ensure_edge(
            session,
            tenant_id=tenant_id,
            graph_scope=EXECUTION_SCOPE,
            source_node_id=goal_node.id,
            target_node_id=i_node.id,
            relation="spawns",
        )
        if intent.status == "completed" and intent.output_payload:
            r_node = await _upsert_node(
                session,
                tenant_id=tenant_id,
                graph_scope=EXECUTION_SCOPE,
                node_key=f"result:{intent.id}",
                node_type="result",
                label=f"Result: {intent.title[:60]}",
                attributes={"kind": str(intent.output_payload.get("kind", "output"))},
            )
            await _ensure_edge(
                session,
                tenant_id=tenant_id,
                graph_scope=EXECUTION_SCOPE,
                source_node_id=i_node.id,
                target_node_id=r_node.id,
                relation="produces",
            )
