"""End-to-end tests for Layer 1 read-only shipper + Layer 2 deterministic containment policy."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.governance.containment_policy import evaluate_containment_proposal
from backend_api.shared.database import Base
from backend_api.traffic_intel.log_replay import parse_replay_records
from backend_api.traffic_intel.network_intelligence import run_network_intelligence_analysis
from backend_api.traffic_intel.pipeline import normalize_event
from scripts.telemetry_shipper_readonly import read_jsonl_batch


@pytest.mark.asyncio
async def test_shipper_to_network_agents_to_policy_guardrails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Layer 1: Read-only JSONL shipper reads Suricata/nginx logs & drops secrets
    log_file = tmp_path / "eve.jsonl"
    log_file.write_text(
        "\n".join(
            [
                json.dumps({
                    "timestamp": "2026-12-25T06:00:00Z",
                    "event_type": "alert",
                    "src_ip": "198.51.100.42",
                    "dest_ip": "203.0.113.10",
                    "proto": "TCP",
                    "dest_port": 22,
                    "alert": {"signature": "Repeated SSH connection attempts"},
                    "authorization": "Bearer must-be-dropped",
                }),
                json.dumps({
                    "timestamp": "2026-12-25T06:00:05Z",
                    "event_type": "dns",
                    "src_ip": "198.51.100.42",
                    "dest_ip": "10.0.0.53",
                    "proto": "UDP",
                    "app_proto": "dns",
                    "dns": {"rrname": "x" * 50 + ".example.invalid", "rrtype": "TXT", "rcode": "NXDOMAIN"},
                }),
                "not-valid-json",
            ]
        ) + "\n",
        encoding="utf-8",
    )

    batch, _ = read_jsonl_batch(log_file, max_records=10)
    assert len(batch) == 2
    assert "authorization" not in batch[0]

    # 2. Replay normalizer + Network AI Analysis (Level C, 9 agents)
    accepted, rejected = parse_replay_records(batch, source_format="auto")
    assert len(accepted) == 2
    assert rejected == []

    tid = uuid4()
    normalized = [normalize_event(ev, tenant_id=tid) for ev in accepted]

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with session_factory() as db:
        analysis = await run_network_intelligence_analysis(db, tenant_id=tid, events=normalized, depth="C")
        await db.commit()
    await engine.dispose()

    assert len(analysis["selected_agents"]) == 9
    assert analysis["dns_analytics"]["nxdomain_count"] == 1
    assert analysis["enforcement_executed"] is False

    # 3. Deterministic containment policy guardrails
    monkeypatch.delenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY", raising=False)
    monkeypatch.delenv("PHANTOMNET_AUDIT_HMAC_KEY", raising=False)

    # Blocked without HMAC signing key
    no_hmac = evaluate_containment_proposal(
        target="198.51.100.42",
        action_type="simulated_block_ip",
        confidence=0.92,
        evidence_refs=[e.event_id for e in normalized],
    )
    assert no_hmac.allowed_for_human_review is False
    assert "hmac_audit_signing_not_configured" in no_hmac.blocked_reasons

    # Configure strong HMAC key
    monkeypatch.setenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY", "k" * 40)

    # Protected loopback/metadata/critical assets ALWAYS blocked
    for protected in ("127.0.0.1", "::1", "169.254.169.254", "svc-auth"):
        res = evaluate_containment_proposal(
            target=protected,
            action_type="simulated_block_ip",
            confidence=0.99,
            evidence_refs=["ev-1"],
        )
        assert res.allowed_for_human_review is False
        assert "protected_asset_or_reserved_ip" in res.blocked_reasons

    # Kill switch blocks everything immediately
    ks = evaluate_containment_proposal(
        target="198.51.100.42",
        action_type="simulated_block_ip",
        confidence=0.95,
        evidence_refs=["ev-1"],
        kill_switch_active=True,
    )
    assert ks.allowed_for_human_review is False
    assert "kill_switch_active" in ks.blocked_reasons

    # Valid proposal passes for HUMAN review (signed, bounded TTL, never self-approved/executed)
    ok = evaluate_containment_proposal(
        target="198.51.100.42",
        action_type="simulated_block_ip",
        confidence=0.92,
        evidence_refs=[e.event_id for e in normalized],
        ttl_seconds=99999,
    )
    assert ok.allowed_for_human_review is True
    assert ok.blocked_reasons == []
    assert ok.ttl_seconds == 3600
    assert ok.requires_human_approval is True
    assert ok.can_self_approve is False
    assert ok.audit_signature and len(ok.audit_signature) == 64
    assert ok.enforcement_enabled is False
    assert ok.enforcement_executed is False
    assert ok.is_simulated is True
