"""PhantomNet V1.5 end-to-end unified defence intelligence orchestration tests."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.correlation_engine.telemetry_replication import (
    DisabledTelemetryReplicationTransport,
    KafkaTelemetryReplicationTransport,
)
from backend_api.gateway_service import traffic_intel_routes
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.runtime.v06_decision_quality import run_v06_decision_quality
from backend_api.shared.database import Base, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter
from backend_api.traffic_intel.models import NormalizedTrafficEvent


def _forbid_live(*args, **kwargs):
    raise AssertionError("Live adapter must never be called during V1.5 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V1.5 tests.")


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_v15_end_to_end_orchestration_prioritization_memory_and_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "v15_orch.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("v15-a", tid_a)}

    def _app(sf):
        app = FastAPI()
        app.include_router(traffic_intel_routes.router)

        async def _db():
            async with sf() as db:
                yield db

        async def _usr():
            return holder["user"]

        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[get_current_user] = _usr
        return app

    eng = create_async_engine(db_url, future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)

    high_evs = [
        NormalizedTrafficEvent(
            event_id=f"v15-h-{i}", tenant_id=tid_a, timestamp=f"2026-12-26T14:00:0{i}Z",
            source_id="203.0.113.88", destination_id="h-crit", protocol_label="TCP",
            event_category="connection", direction="inbound",
            metadata={"outcome": "ssh_auth_failed", "dest_port": 22},
            is_synthetic=True, provenance="offline_replay:auth", scenario="v15_high",
        )
        for i in range(6)
    ] + [
        NormalizedTrafficEvent(
            event_id="v15-h-ok", tenant_id=tid_a, timestamp="2026-12-26T14:00:20Z",
            source_id="203.0.113.88", destination_id="h-crit", protocol_label="TCP",
            event_category="connection", direction="inbound",
            metadata={"outcome": "ssh_auth_accepted", "dest_port": 22},
            is_synthetic=True, provenance="offline_replay:auth", scenario="v15_high",
        ),
        NormalizedTrafficEvent(
            event_id="v15-h-z", tenant_id=tid_a, timestamp="2026-12-26T14:00:21Z",
            source_id="203.0.113.88", destination_id="h-crit", protocol_label="TCP",
            event_category="connection", direction="inbound",
            metadata={"service": "ssh", "dest_port": 22},
            is_synthetic=True, provenance="offline_replay:zeek", scenario="v15_high",
        ),
    ]
    low_evs = [
        NormalizedTrafficEvent(
            event_id="v15-l-1", tenant_id=tid_a, timestamp="2026-12-26T14:05:00Z",
            source_id="203.0.113.9", destination_id="h-low", protocol_label="TCP",
            event_category="connection", direction="inbound",
            metadata={"service": "ssl", "dest_port": 443},
            is_synthetic=True, provenance="offline_replay:zeek", scenario="v15_low",
        )
    ]

    try:
        with (
            patch.object(EndpointContainmentAdapter, "execute", _forbid_live),
            patch.object(AwsSecurityGroupContainmentAdapter, "execute", _forbid_live),
            patch.object(WazuhActiveResponseContainmentAdapter, "execute", _forbid_live),
            patch.object(KafkaTelemetryReplicationTransport, "deliver", _forbid_live_async),
            patch.object(DisabledTelemetryReplicationTransport, "deliver", _forbid_live_async),
        ):
            async with sf() as db:
                r_high = await run_v06_decision_quality(
                    db, tenant_id=tid_a, events=high_evs,
                    extra_claims=[{"claim_id": "bad", "claim_type": "compromise_suspected", "statement": "bad", "supporting_event_ids": ["ghost-1"]}],
                )
                r_low = await run_v06_decision_quality(db, tenant_id=tid_a, events=low_evs)

            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf)), base_url="http://v15.test") as client:
                # Full workflow steps on high-priority report
                await client.post(
                    f"/api/platform/traffic-intelligence/v06/reports/{r_high['report_id']}/notes",
                    json={"note": "Disputed SSH sequence", "review_status": "needs_review"},
                )
                await client.post(
                    f"/api/platform/traffic-intelligence/v06/reports/{r_high['report_id']}/copilot/decisions",
                    json={"step_id": "rec-resolve-dispute", "decision": "accepted"},
                )
                await client.post(
                    f"/api/platform/traffic-intelligence/v06/reports/{r_high['report_id']}/lifecycle",
                    json={"to_state": "investigating", "reason": "Triage started", "owner": "soc-lead"},
                )

                # Prioritization ranks disputed critical investigating report above open low report
                orch = (await client.get("/api/platform/traffic-intelligence/v06/orchestration")).json()["data"]
                assert orch["total_investigations"] == 2
                assert orch["prioritized_queue"][0]["report_id"] == r_high["report_id"]
                assert orch["prioritized_queue"][0]["priority_tier"] == "p1"
                assert orch["lifecycle_distribution"]["investigating"] == 1
                assert orch["enforcement_executed"] is False

                # Intelligence memory matches shared provenance (`offline_replay:zeek`), marked historical_only
                mem = (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{r_low['report_id']}/memory")).json()["data"]
                assert mem["total"] == 1
                assert mem["items"][0]["report_id"] == r_high["report_id"]
                assert mem["items"][0]["historical_only"] is True
                assert mem["items"][0]["is_current_fact"] is False
                assert "offline_replay:zeek" in mem["items"][0]["shared_sources"]

                # Strict tenant isolation
                holder["user"] = _user("v15-b", tid_b)
                orch_b = (await client.get("/api/platform/traffic-intelligence/v06/orchestration")).json()["data"]
                assert orch_b["total_investigations"] == 0
                assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{r_low['report_id']}/memory")).status_code == 404
    finally:
        await eng.dispose()
