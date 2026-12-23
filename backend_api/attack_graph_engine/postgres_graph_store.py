"""PostgreSQL-backed tenant graph store implementing the TenantGraphStore protocol.

Uses relational `graph_nodes` and `graph_edges` tables with database-enforced
composite foreign keys preventing cross-tenant or cross-scope edges.
Reuses bounded path enumeration from `governed_attack_paths` for exact parity
with `InMemoryTenantGraphStore`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

import networkx as nx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend_api.attack_graph_engine.governed_attack_paths import (
    AttackGraphEdge,
    AttackGraphNode,
    AttackPathAnalysis,
    AttackPathQuery,
    GraphProjectionResult,
    _bounded_simple_paths,
    _canonical_tenant_id,
    _deduplicate,
    _path_record,
)
from backend_api.shared.database import AsyncSessionLocal, GraphEdgeRow, GraphNodeRow


ATTACK_PATH_SCOPE = "attack_path"


class PostgresTenantGraphStore:
    """Tenant-isolated relational graph store backed by SQLAlchemy (PostgreSQL / SQLite)."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        *,
        graph_scope: str = ATTACK_PATH_SCOPE,
    ) -> None:
        self._session_factory = session_factory or AsyncSessionLocal
        self._graph_scope = graph_scope

    async def replace_snapshot(
        self,
        tenant_id: str,
        nodes: list[AttackGraphNode],
        edges: list[AttackGraphEdge],
    ) -> GraphProjectionResult:
        canonical_tenant = _canonical_tenant_id(tenant_id)
        tenant_uuid = UUID(canonical_tenant)

        if any(node.tenant_id != canonical_tenant for node in nodes):
            raise ValueError("Graph projection contains a node owned by a different tenant.")

        node_ids_by_key: dict[str, UUID] = {}
        for node in nodes:
            node_ids_by_key[node.node_id] = uuid4()

        for edge in edges:
            if edge.source_node_id not in node_ids_by_key or edge.target_node_id not in node_ids_by_key:
                raise ValueError("Graph projection edge references a node outside the tenant snapshot.")

        projected_at = datetime.now(timezone.utc)
        async with self._session_factory() as session:
            await session.execute(
                delete(GraphEdgeRow).where(
                    GraphEdgeRow.tenant_id == tenant_uuid,
                    GraphEdgeRow.graph_scope == self._graph_scope,
                )
            )
            await session.execute(
                delete(GraphNodeRow).where(
                    GraphNodeRow.tenant_id == tenant_uuid,
                    GraphNodeRow.graph_scope == self._graph_scope,
                )
            )

            for node in nodes:
                session.add(
                    GraphNodeRow(
                        id=node_ids_by_key[node.node_id],
                        tenant_id=tenant_uuid,
                        graph_scope=self._graph_scope,
                        node_key=node.node_id,
                        node_type=node.kind,
                        label=node.label,
                        risk_score=node.risk_score,
                        evidence_ids=list(node.evidence_ids),
                        attributes=dict(node.attributes),
                        created_at=projected_at,
                        updated_at=projected_at,
                    )
                )

            await session.flush()

            for edge in edges:
                session.add(
                    GraphEdgeRow(
                        id=uuid4(),
                        tenant_id=tenant_uuid,
                        graph_scope=self._graph_scope,
                        source_node_id=node_ids_by_key[edge.source_node_id],
                        target_node_id=node_ids_by_key[edge.target_node_id],
                        relation=edge.relationship,
                        weight=1.0,
                        risk_score=edge.risk_score,
                        evidence_ids=list(edge.evidence_ids),
                        attributes={},
                        created_at=projected_at,
                    )
                )

            await session.commit()

        return GraphProjectionResult(
            tenant_id=canonical_tenant,
            node_count=len(nodes),
            edge_count=len(edges),
            projected_at=projected_at,
        )

    async def analyze(self, tenant_id: str, query: AttackPathQuery) -> AttackPathAnalysis:
        canonical_tenant = _canonical_tenant_id(tenant_id)
        tenant_uuid = UUID(canonical_tenant)

        async with self._session_factory() as session:
            node_rows = (
                await session.execute(
                    select(GraphNodeRow).where(
                        GraphNodeRow.tenant_id == tenant_uuid,
                        GraphNodeRow.graph_scope == self._graph_scope,
                    )
                )
            ).scalars().all()
            edge_rows = (
                await session.execute(
                    select(GraphEdgeRow).where(
                        GraphEdgeRow.tenant_id == tenant_uuid,
                        GraphEdgeRow.graph_scope == self._graph_scope,
                    )
                )
            ).scalars().all()

        graph = nx.DiGraph()
        key_by_uuid: dict[UUID, str] = {}
        for row in node_rows:
            key_by_uuid[row.id] = row.node_key
            record = AttackGraphNode(
                node_id=row.node_key,
                tenant_id=str(row.tenant_id),
                kind=row.node_type,
                label=row.label,
                risk_score=int(row.risk_score or 0),
                evidence_ids=list(row.evidence_ids or []),
                attributes=dict(row.attributes or {}),
            )
            graph.add_node(row.node_key, record=record)

        for row in edge_rows:
            src_key = key_by_uuid.get(row.source_node_id)
            dst_key = key_by_uuid.get(row.target_node_id)
            if src_key is None or dst_key is None:
                continue
            record = AttackGraphEdge(
                source_node_id=src_key,
                target_node_id=dst_key,
                relationship=row.relation,
                evidence_ids=list(row.evidence_ids or []),
                risk_score=int(row.risk_score or 0),
            )
            graph.add_edge(src_key, dst_key, record=record)

        if not graph.has_node(query.source_node_id):
            raise LookupError("Source node was not found for the authenticated tenant.")
        if not graph.has_node(query.target_node_id):
            raise LookupError("Target node was not found for the authenticated tenant.")

        paths = _bounded_simple_paths(graph, query)
        path_records = [_path_record(graph, node_ids) for node_ids in paths]
        node_ids = _deduplicate([node_id for path in paths for node_id in path])
        return AttackPathAnalysis(
            tenant_id=canonical_tenant,
            source_node_id=query.source_node_id,
            target_node_id=query.target_node_id,
            paths=path_records,
            nodes=[graph.nodes[node_id]["record"] for node_id in node_ids],
        )
