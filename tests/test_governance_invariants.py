"""Phase 0 governance invariant & tamper-evidence tests (simulation-only).

Verifies:
- Proposal invariants (`enforcement_enabled=False`, `enforcement_executed=False`,
  `is_simulated=True`, `requires_human_approval=True`, `can_self_approve=False`).
- Spies on ALL FOUR live adapters (`EndpointContainmentAdapter`,
  `AwsSecurityGroupContainmentAdapter`, `WazuhActiveResponseContainmentAdapter`,
  `KafkaTelemetryReplicationTransport` / `DisabledTelemetryReplicationTransport`)
  are never called at any stage.
- Missing approval, rejected approval, self-approval, reused approval, and
  approval bound to a different target are all rejected.
- Normal `approve -> simulate -> verify -> rollback` restores previous simulated state.
- Adapter reporting `enforced=False` cannot be falsely verified or rolled back.
- Altered, deleted, and reordered audit rows all fail `verify_chain()`, and
  altered standalone payloads fail `verify_audit_payload()`.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend_api.audit_log_collector.integrity import verify_chain
from backend_api.correlation_engine.telemetry_replication import (
    DisabledTelemetryReplicationTransport,
    KafkaTelemetryReplicationTransport,
)
from backend_api.governance.containment_policy import evaluate_containment_proposal
from backend_api.governance.simulator import run_simulated_response
from backend_api.shared.audit_signing import sign_audit_payload, verify_audit_payload
from backend_api.shared.database import Base, ContainmentAuditRecordRow
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.governed_containment import GovernedContainmentService
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter
from phantomnet_core.contracts import ContainmentApproval, ContainmentRequest

TENANT_ID = "00000000-0000-0000-0000-000000000001"
SIGNING_KEY = "s" * 40
KEY_ID = "sim-invariant-key"


def _forbid_live_call(*args, **kwargs):
    raise AssertionError("Live adapter or replication transport must never be called in simulation mode.")


async def _forbid_live_async_call(*args, **kwargs):
    raise AssertionError("Live replication transport must never be called in simulation mode.")


def _make_request(target: str, idempotency_key: str, requested_by: str = "analyst-1") -> ContainmentRequest:
    return ContainmentRequest(
        tenant_id=TENANT_ID,
        action="isolate_endpoint",
        target=target,
        asset_id=target,
        requested_by=requested_by,
        idempotency_key=idempotency_key,
        parameters={"is_simulated": True},
        requires_approval=True,
        automatic_enforcement=False,
    )


def _rows_to_dicts(rows: list[ContainmentAuditRecordRow]) -> list[dict]:
    return [
        {
            "record_id": r.record_id,
            "timestamp": r.timestamp,
            "actor_id": r.actor_id,
            "action": r.action,
            "payload": dict(r.payload),
            "previous_hash": r.previous_hash,
            "record_hash": r.record_hash,
            "signature": r.signature,
            "signature_key_id": r.signature_key_id,
        }
        for r in rows
    ]


@pytest.mark.asyncio
async def test_governed_lifecycle_spies_all_four_live_adapters_and_enforces_invariants(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY", SIGNING_KEY)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    sim_state = {"endpoint-sim-01": "normal", "endpoint-other-02": "normal"}
    adapter_exec_calls: list[str] = []

    class InMemorySimAdapter:
        name = "in-memory-simulation-adapter"

        def execute(self, request: ContainmentRequest, approval: ContainmentApproval) -> dict:
            assert request.automatic_enforcement is False
            adapter_exec_calls.append(request.request_id)
            sim_state[request.target] = "simulated_isolated"
            return {
                "enforced": True,
                "verified": True,
                "rollback_available": True,
                "detail": "In-memory simulation isolated.",
            }

        def rollback(self, request: ContainmentRequest, approval: ContainmentApproval) -> dict:
            sim_state[request.target] = "normal"
            return {
                "enforced": False,
                "verified": True,
                "detail": "In-memory simulation restored.",
            }

    try:
        with (
            patch.object(EndpointContainmentAdapter, "execute", _forbid_live_call),
            patch.object(EndpointContainmentAdapter, "rollback", _forbid_live_call),
            patch.object(AwsSecurityGroupContainmentAdapter, "execute", _forbid_live_call),
            patch.object(AwsSecurityGroupContainmentAdapter, "rollback", _forbid_live_call),
            patch.object(WazuhActiveResponseContainmentAdapter, "execute", _forbid_live_call),
            patch.object(WazuhActiveResponseContainmentAdapter, "rollback", _forbid_live_call),
            patch.object(KafkaTelemetryReplicationTransport, "deliver", _forbid_live_async_call),
            patch.object(DisabledTelemetryReplicationTransport, "deliver", _forbid_live_async_call),
        ):
            svc = GovernedContainmentService(
                session_factory=sessions,
                adapter=InMemorySimAdapter(),
                audit_signing_key=SIGNING_KEY,
                audit_key_id=KEY_ID,
            )

            # 1. Policy proposal invariants
            proposal = evaluate_containment_proposal(
                target="endpoint-sim-01",
                action_type="simulated_containment",
                confidence=0.91,
                evidence_refs=["ev-sim-1"],
                ttl_seconds=300,
            )
            assert proposal.enforcement_enabled is False
            assert proposal.enforcement_executed is False
            assert proposal.is_simulated is True
            assert proposal.requires_human_approval is True
            assert proposal.can_self_approve is False

            # 2. Missing approval blocks execution
            req_rejected, _ = await svc.request(_make_request("endpoint-sim-01", "invariant-missing-0001"))
            with pytest.raises(PermissionError, match="approved request"):
                await svc.execute(TENANT_ID, req_rejected.request_id, "admin-1")

            # 3. Self-approval blocks approval & audits event
            with pytest.raises(PermissionError, match="SELF_APPROVAL_BLOCKED"):
                await svc.approve(
                    ContainmentApproval(
                        request_id=req_rejected.request_id,
                        tenant_id=TENANT_ID,
                        decision="approved",
                        decided_by="analyst-1",
                        reason="Attempted self-approval.",
                    )
                )

            # 4. Rejected approval blocks execution
            await svc.approve(
                ContainmentApproval(
                    request_id=req_rejected.request_id,
                    tenant_id=TENANT_ID,
                    decision="rejected",
                    decided_by="admin-1",
                    reason="Insufficient corroborating evidence.",
                )
            )
            with pytest.raises(PermissionError, match="approved request"):
                await svc.execute(TENANT_ID, req_rejected.request_id, "admin-1")
            assert sim_state["endpoint-sim-01"] == "normal"

            # 5. Normal lifecycle: approve -> simulate -> verify -> rollback
            req_ok, _ = await svc.request(_make_request("endpoint-sim-01", "invariant-happy-0002"))
            req_other, _ = await svc.request(_make_request("endpoint-other-02", "invariant-other-0003"))

            approval_ok = await svc.approve(
                ContainmentApproval(
                    request_id=req_ok.request_id,
                    tenant_id=TENANT_ID,
                    decision="approved",
                    decided_by="admin-1",
                    reason="Verified synthetic evidence.",
                )
            )

            # 6. Approval applied to a different target does NOT authorize req_other
            with pytest.raises(PermissionError, match="approved request"):
                await svc.execute(TENANT_ID, req_other.request_id, "admin-1")
            assert sim_state["endpoint-other-02"] == "normal"
            assert approval_ok.request_id != req_other.request_id

            # 7. Reused approval cannot re-approve the same request
            with pytest.raises(ValueError, match="no longer awaiting"):
                await svc.approve(
                    ContainmentApproval(
                        request_id=req_ok.request_id,
                        tenant_id=TENANT_ID,
                        decision="approved",
                        decided_by="admin-2",
                        reason="Second approval attempt.",
                    )
                )

            sim_out = run_simulated_response(
                category="simulated_containment",
                title="endpoint-sim-01",
                evidence_count=1,
            )
            assert sim_out.is_simulated is True
            assert sim_out.metadata["enforcement_executed"] is False

            exec_res = await svc.execute(TENANT_ID, req_ok.request_id, "admin-1")
            assert exec_res.status == "verified"
            assert exec_res.rollback_available is True
            assert sim_state["endpoint-sim-01"] == "simulated_isolated"

            # Re-executing with the same approval is idempotent and does NOT call adapter twice
            exec_repeat = await svc.execute(TENANT_ID, req_ok.request_id, "admin-1")
            assert exec_repeat.execution_id == exec_res.execution_id
            assert adapter_exec_calls == [req_ok.request_id]

            # Rollback restores previous simulated state
            rb_res = await svc.rollback(TENANT_ID, req_ok.request_id, "admin-1")
            assert rb_res.status == "rolled_back"
            assert rb_res.rolled_back is True
            assert sim_state["endpoint-sim-01"] == "normal"

            # 8. Audit chain tamper detection: valid, altered, deleted, reordered
            async with sessions() as s:
                rows = list(
                    await s.scalars(
                        select(ContainmentAuditRecordRow).order_by(ContainmentAuditRecordRow.id)
                    )
                )
            records = _rows_to_dicts(rows)
            assert len(records) >= 6
            assert verify_chain(records, signing_key=SIGNING_KEY, require_signature=True, expected_key_id=KEY_ID) is True

            # Altered record fails chain verification
            altered = [dict(r, payload=dict(r["payload"])) for r in records]
            altered[0]["payload"]["target"] = "svc-auth"
            assert verify_chain(altered, signing_key=SIGNING_KEY, require_signature=True, expected_key_id=KEY_ID) is False

            # Deleted middle row fails chain verification
            deleted = records[:1] + records[2:]
            assert verify_chain(deleted, signing_key=SIGNING_KEY, require_signature=True, expected_key_id=KEY_ID) is False

            # Reordered rows fail chain verification
            reordered = [records[1], records[0]] + records[2:]
            assert verify_chain(reordered, signing_key=SIGNING_KEY, require_signature=True, expected_key_id=KEY_ID) is False

            # KNOWN LIMITATION: deleting the last row (tail truncation) is NOT detected
            # by verify_chain() alone without a separately pinned expected tail hash or count.
            truncated_tail = records[:-1]
            tail_detected = not verify_chain(
                truncated_tail, signing_key=SIGNING_KEY, require_signature=True, expected_key_id=KEY_ID
            )
            assert tail_detected is False, "If tail truncation is now detected, update limitation docs."

            # Standalone HMAC payload tamper detection
            payload = {
                "request_id": req_ok.request_id,
                "target": "endpoint-sim-01",
                "is_simulated": True,
                "enforcement_executed": False,
            }
            sig = sign_audit_payload(payload, key=SIGNING_KEY)
            assert verify_audit_payload(payload, sig, key=SIGNING_KEY) is True
            assert verify_audit_payload({**payload, "enforcement_executed": True}, sig, key=SIGNING_KEY) is False
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_unenforced_adapter_cannot_be_falsely_verified_or_rolled_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY", SIGNING_KEY)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    class UnenforcedAdapter:
        name = "unenforced-dry-run"

        def execute(self, request: ContainmentRequest, approval: ContainmentApproval) -> dict:
            return {"enforced": False, "verified": True, "rollback_available": True, "detail": "Not enforced."}

        def rollback(self, request: ContainmentRequest, approval: ContainmentApproval) -> dict:
            return {"enforced": False, "verified": True, "detail": "No-op rollback."}

    try:
        svc = GovernedContainmentService(
            session_factory=sessions,
            adapter=UnenforcedAdapter(),
            audit_signing_key=SIGNING_KEY,
            audit_key_id=KEY_ID,
        )
        req, _ = await svc.request(_make_request("endpoint-sim-01", "invariant-unenforced-0001"))
        await svc.approve(
            ContainmentApproval(
                request_id=req.request_id,
                tenant_id=TENANT_ID,
                decision="approved",
                decided_by="admin-1",
                reason="Check fail-closed verification.",
            )
        )
        exec_res = await svc.execute(TENANT_ID, req.request_id, "admin-1")
        assert exec_res.status == "failed"
        assert exec_res.rollback_available is False
        with pytest.raises(PermissionError, match="verified execution"):
            await svc.rollback(TENANT_ID, req.request_id, "admin-1")
    finally:
        await engine.dispose()
