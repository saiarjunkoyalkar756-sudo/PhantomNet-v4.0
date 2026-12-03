"""Deterministic Lateral-Movement Attack Graph & Blast-Radius Analyzer."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class GraphEdge:
    """Directed reachability edge between two infrastructure nodes."""

    source: str
    target: str
    relation: str = "reachable"


@dataclass(frozen=True)
class AttackPathAnalysis:
    """Shortest path and blast-radius result from an entry node."""

    source_node: str
    target_node: str
    reachable: bool
    shortest_path: tuple[str, ...]
    hop_count: int
    blast_radius_nodes: tuple[str, ...]


def analyze_attack_graph(
    *,
    edges: Iterable[GraphEdge],
    source_node: str,
    target_node: str,
) -> AttackPathAnalysis:
    """Compute shortest lateral-movement path and full reachable blast radius via BFS."""
    adj: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        adj[edge.source].append(edge.target)

    # Full blast radius
    visited: set[str] = {source_node}
    queue: deque[str] = deque([source_node])
    parent: dict[str, str | None] = {source_node: None}

    while queue:
        current = queue.popleft()
        for nxt in adj.get(current, ()):
            if nxt not in visited:
                visited.add(nxt)
                parent[nxt] = current
                queue.append(nxt)

    blast_radius = tuple(sorted(n for n in visited if n != source_node))
    if target_node not in visited:
        return AttackPathAnalysis(
            source_node=source_node,
            target_node=target_node,
            reachable=False,
            shortest_path=(),
            hop_count=0,
            blast_radius_nodes=blast_radius,
        )

    path: list[str] = []
    cur: str | None = target_node
    while cur is not None:
        path.append(cur)
        cur = parent.get(cur)
    path.reverse()

    return AttackPathAnalysis(
        source_node=source_node,
        target_node=target_node,
        reachable=True,
        shortest_path=tuple(path),
        hop_count=max(0, len(path) - 1),
        blast_radius_nodes=blast_radius,
    )
