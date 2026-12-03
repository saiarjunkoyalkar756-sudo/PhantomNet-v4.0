"""Tests for lateral-movement attack graph path analyzer."""
from __future__ import annotations

from backend_api.attack_graph_engine.enterprise_path_analyzer import GraphEdge, analyze_attack_graph


def test_computes_shortest_path_and_blast_radius():
    edges = [
        GraphEdge(source="ingress-lb", target="api-pod"),
        GraphEdge(source="api-pod", target="worker-pod"),
        GraphEdge(source="worker-pod", target="vault-db"),
        GraphEdge(source="api-pod", target="redis-cache"),
    ]
    result = analyze_attack_graph(edges=edges, source_node="ingress-lb", target_node="vault-db")
    assert result.reachable is True
    assert result.shortest_path == ("ingress-lb", "api-pod", "worker-pod", "vault-db")
    assert result.hop_count == 3
    assert set(result.blast_radius_nodes) == {"api-pod", "worker-pod", "vault-db", "redis-cache"}


def test_handles_unreachable_target_cleanly():
    edges = [GraphEdge(source="edge-proxy", target="public-web")]
    result = analyze_attack_graph(edges=edges, source_node="edge-proxy", target_node="airgapped-hsm")
    assert result.reachable is False
    assert result.shortest_path == ()
