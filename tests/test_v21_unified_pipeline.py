"""PhantomNet V2.1 unified offline raw-log pipeline end-to-end tests."""

from __future__ import annotations

from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.correlation_engine.telemetry_replication import (
    DisabledTelemetryReplicationTransport,
    KafkaTelemetryReplicationTransport,
)
from backend_api.runtime.v06_decision_quality import run_v06_decision_quality
from backend_api.shared.database import Base
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter
from backend_api.traffic_intel.unified_pipeline import (
    UNIFIED_SCHEMA_VERSION,
    ingest_unified_offline_lines,
)


def _forbid_live(*args, **kwargs):
    raise AssertionError("Live adapter must never be called during V2.1 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V2.1 tests.")


@pytest.mark.asyncio
async def test_v21_raw_multi_source_parse_dedupe_hmac_and_9_agent_integration() -> None:
    tid = uuid4()
    ssh_fail = "2026-12-26T16:00:01Z host-ssh sshd[10]: Failed password for invalid user alice from 203.0.113.77 port 50001 ssh2"
    raw_bundle = {
        "ssh": [
            ssh_fail,
            ssh_fail,  # duplicate -> deduplicated
            "2026-12-26T16:00:02Z host-ssh sshd[11]: Failed password for invalid user bob from 203.0.113.77 port 50002 ssh2",
            "2026-12-26T16:00:03Z host-ssh sshd[12]: Failed password for invalid user carol from 203.0.113.77 port 50003 ssh2",
            "2026-12-26T16:00:04Z host-ssh sshd[13]: Failed password for invalid user dave from 203.0.113.77 port 50004 ssh2",
            "2026-12-26T16:00:05Z host-ssh sshd[14]: Failed password for invalid user eve from 203.0.113.77 port 50005 ssh2",
            "2026-12-26T16:00:10Z host-ssh sshd[15]: Accepted password for invalid user alice from 203.0.113.77 port 50006 ssh2",
        ],
        "pfirewall": [
            "#Fields: date time action protocol src-ip dst-ip src-port dst-port",
            "2026-12-26 16:00:11 DROP TCP 203.0.113.77 198.51.100.10 51000 22",
        ],
        "zeek": [
            '{"ts":"2026-12-26T16:00:12Z","id.orig_h":"203.0.113.77","id.resp_h":"198.51.100.10","id.resp_p":22,"proto":"tcp","service":"ssh"}',
            '{"ts":"2026-12-26T16:00:13Z","id.orig_h":"203.0.113.77","id.resp_h":"198.51.100.53","id.resp_p":53,"proto":"udp","query":"example.invalid"}',
        ],
        "web": [
            '203.0.113.77 - - [2026-12-26T16:00:14Z] "GET /admin/../etc/passwd HTTP/1.1" 404',
        ],
        "unknown_source": ["ignored line"],
    }

    ingested = ingest_unified_offline_lines(raw_bundle, tenant_id=tid, hmac_key="test-only-hmac-key")
    assert ingested["schema_version"] == UNIFIED_SCHEMA_VERSION
    assert ingested["deduplicated_count"] == 1
    assert ingested["skipped_count"] == 2  # pfirewall header + unknown_source
    assert ingested["password_spraying_pseudonymization"] == "hmac_sha256"
    assert set(ingested["source_counts"].keys()) == {
        "offline_replay:auth",
        "offline_replay:firewall",
        "offline_replay:zeek",
        "offline_replay:web",
    }

    # Confirm raw usernames never leak into metadata
    for ev in ingested["events"]:
        if ev.provenance == "offline_replay:auth":
            assert "account_token" in ev.metadata
            assert "alice" not in str(ev.metadata)

    # Confirm "Accepted password for invalid user ..." parsed as accepted (not failed)
    accepted = [e for e in ingested["events"] if e.metadata.get("outcome") == "ssh_auth_accepted"]
    assert len(accepted) == 1

    # Feed directly into existing 9-agent defence core + V0.6/V0.7/V1.2 engine
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    try:
        with (
            patch.object(EndpointContainmentAdapter, "execute", _forbid_live),
            patch.object(AwsSecurityGroupContainmentAdapter, "execute", _forbid_live),
            patch.object(WazuhActiveResponseContainmentAdapter, "execute", _forbid_live),
            patch.object(KafkaTelemetryReplicationTransport, "deliver", _forbid_live_async),
            patch.object(DisabledTelemetryReplicationTransport, "deliver", _forbid_live_async),
        ):
            async with sessions() as db:
                rpt = await run_v06_decision_quality(db, tenant_id=tid, events=ingested["events"])

        assert rpt["agent_count"] == 9
        assert rpt["evidence_intelligence"]["independent_source_count"] == 4
        assert rpt["evidence_completeness"]["score"] > 0.8
        assert rpt["enforcement_enabled"] is False
        assert rpt["enforcement_executed"] is False
        assert rpt["is_simulated"] is True
        assert rpt["can_self_approve"] is False
    finally:
        await engine.dispose()
