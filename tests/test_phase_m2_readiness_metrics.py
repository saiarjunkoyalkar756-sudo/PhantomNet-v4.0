"""Phase M2 regression tests: unified /metrics output and optional /ready dependency rules."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from backend_api.shared.control_plane_contracts import (
    GATEWAY_REQUIRED_DEPENDENCIES,
    resolve_gateway_required_dependencies,
)
from backend_api.shared.service_factory import create_phantom_service


def test_resolve_gateway_required_dependencies_modes():
    # Community default (PostgreSQL + Redis, optional Kafka/Neo4j disabled)
    assert resolve_gateway_required_dependencies({}) == ("database", "redis")
    assert resolve_gateway_required_dependencies(
        {"PHANTOMNET_GRAPH_BACKEND": "postgres"}
    ) == ("database", "redis")

    # Optional Neo4j explicitly enabled or selected as graph backend
    assert resolve_gateway_required_dependencies(
        {"PHANTOMNET_GRAPH_BACKEND": "neo4j"}
    ) == ("database", "redis", "neo4j")
    assert resolve_gateway_required_dependencies(
        {"PHANTOMNET_ENABLE_NEO4J": "true"}
    ) == ("database", "redis", "neo4j")

    # Optional Kafka explicitly enabled
    assert resolve_gateway_required_dependencies(
        {"PHANTOMNET_ENABLE_KAFKA": "true"}
    ) == ("database", "redis", "kafka")

    # Both enabled
    assert resolve_gateway_required_dependencies(
        {"PHANTOMNET_GRAPH_BACKEND": "neo4j", "PHANTOMNET_ENABLE_KAFKA": "true"}
    ) == ("database", "redis", "kafka", "neo4j")

    # Redis explicitly optional
    assert resolve_gateway_required_dependencies(
        {"PHANTOMNET_REQUIRE_REDIS": "false"}
    ) == ("database",)

    # Legacy Phase 7 full enterprise contract constant remains unchanged
    assert GATEWAY_REQUIRED_DEPENDENCIES == ("database", "kafka", "redis", "neo4j")


@pytest.mark.asyncio
async def test_metrics_endpoint_exposes_http_and_runtime_metrics_without_duplicates():
    app = create_phantom_service(
        name="M2 Metrics Test",
        description="Test service",
        required_dependencies=("database", "redis"),
    )
    # Exactly one /metrics route registered
    metrics_routes = [r for r in app.routes if getattr(r, "path", None) == "/metrics"]
    assert len(metrics_routes) == 1

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        res = await client.get("/metrics")
        assert res.status_code == 200
        body = res.text
        # Existing HTTP request metrics preserved
        assert "phantomnet_http_requests_total" in body
        assert "phantomnet_http_request_duration_seconds_sum" in body
        # Phase I4 runtime metrics also present
        assert "phantomnet_queue_depth" in body
        assert "phantomnet_active_workers" in body
        assert "phantomnet_dag_duration_seconds_count" in body
        assert "phantomnet_planner_latency_seconds_count" in body


@pytest.mark.asyncio
async def test_ready_endpoint_community_and_failure_scenarios():
    from backend_api.shared import health as health_mod

    async def _fake_check(required_dependencies=()):
        return {
            "status": "degraded" if "neo4j" in required_dependencies else "healthy",
            "readiness": "ready",
            "mode": "active",
            "components": {},
            "required_dependencies": list(required_dependencies),
        }

    # 1. Community PG + Redis healthy -> HTTP 200 even with Kafka/Neo4j disabled
    app_comm = create_phantom_service(
        name="M2 Community",
        description="Test",
        required_dependencies=resolve_gateway_required_dependencies({"PHANTOMNET_GRAPH_BACKEND": "postgres"}),
    )
    with patch.object(
        health_mod,
        "run_standard_health_check",
        new=AsyncMock(
            return_value={
                "status": "degraded",
                "readiness": "ready",
                "mode": "active",
                "components": {
                    "database": {"status": "healthy"},
                    "redis": {"status": "healthy"},
                    "kafka": {"status": "unhealthy"},
                    "neo4j": {"status": "unhealthy"},
                },
                "required_dependencies": ["database", "redis"],
            }
        ),
    ):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_comm),
            base_url="http://testserver",
        ) as client:
            r = await client.get("/ready")
            assert r.status_code == 200

    # 2. PostgreSQL unavailable -> HTTP 503
    with patch.object(
        health_mod,
        "run_standard_health_check",
        new=AsyncMock(
            return_value={
                "status": "degraded",
                "readiness": "not_ready",
                "mode": "active",
                "components": {"database": {"status": "unhealthy"}, "redis": {"status": "healthy"}},
                "required_dependencies": ["database", "redis"],
            }
        ),
    ):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_comm),
            base_url="http://testserver",
        ) as client:
            r = await client.get("/ready")
            assert r.status_code == 503

    # 3. Redis unavailable when required -> HTTP 503
    with patch.object(
        health_mod,
        "run_standard_health_check",
        new=AsyncMock(
            return_value={
                "status": "degraded",
                "readiness": "not_ready",
                "mode": "active",
                "components": {"database": {"status": "healthy"}, "redis": {"status": "unhealthy"}},
                "required_dependencies": ["database", "redis"],
            }
        ),
    ):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_comm),
            base_url="http://testserver",
        ) as client:
            r = await client.get("/ready")
            assert r.status_code == 503

    # 4. Neo4j explicitly enabled but unavailable -> HTTP 503
    app_neo4j = create_phantom_service(
        name="M2 Neo4j",
        description="Test",
        required_dependencies=resolve_gateway_required_dependencies({"PHANTOMNET_GRAPH_BACKEND": "neo4j"}),
    )
    with patch.object(
        health_mod,
        "run_standard_health_check",
        new=AsyncMock(
            return_value={
                "status": "degraded",
                "readiness": "not_ready",
                "mode": "active",
                "components": {
                    "database": {"status": "healthy"},
                    "redis": {"status": "healthy"},
                    "neo4j": {"status": "unhealthy"},
                },
                "required_dependencies": ["database", "redis", "neo4j"],
            }
        ),
    ):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_neo4j),
            base_url="http://testserver",
        ) as client:
            r = await client.get("/ready")
            assert r.status_code == 503

    # 5. Kafka explicitly enabled but unavailable -> HTTP 503
    app_kafka = create_phantom_service(
        name="M2 Kafka",
        description="Test",
        required_dependencies=resolve_gateway_required_dependencies({"PHANTOMNET_ENABLE_KAFKA": "true"}),
    )
    with patch.object(
        health_mod,
        "run_standard_health_check",
        new=AsyncMock(
            return_value={
                "status": "degraded",
                "readiness": "not_ready",
                "mode": "active",
                "components": {
                    "database": {"status": "healthy"},
                    "redis": {"status": "healthy"},
                    "kafka": {"status": "unhealthy"},
                },
                "required_dependencies": ["database", "redis", "kafka"],
            }
        ),
    ):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_kafka),
            base_url="http://testserver",
        ) as client:
            r = await client.get("/ready")
            assert r.status_code == 503
