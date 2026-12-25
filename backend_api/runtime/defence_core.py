"""PhantomNet V0.4 — Unified Intelligence & Autonomous Defence Core.

Unifies all deterministic detectors (SSH, web exploitation, port scanning,
unusual outbound transfer), multi-stage attack-chain correlation, content-checked
QA, risk scoring, governed proposals, optional bounded LLM explanation, and
traceable execution ledger behind ONE canonical orchestration entrypoint.

Safety invariants (hard-coded):
  - `enforcement_enabled=False`
  - `enforcement_executed=False`
  - `is_simulated=True`
  - Rules decide detection; QA decides claim validity; humans decide approval.
  - Optional LLM output only explains findings and can NEVER override QA,
    policy, or approval (`can_self_approve=False`).
  - Zero live adapter calls, zero packet capture, zero DB migrations.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.gateway_service.llm_client import LlmProviderClient, scrub_sensitive_text
from backend_api.gateway_service.provider_config_store import (
    get_public_provider_status,
    get_runtime_provider_config,
)
from backend_api.governance.containment_policy import evaluate_containment_proposal
from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.traffic_intel.intrusion_detectors import (
    IntrusionDetectorConfig,
    correlate_attack_chains,
)
from backend_api.traffic_intel.models import NormalizedTrafficEvent
from backend_api.traffic_intel.ssh_detection import (
    SshDetectionConfig,
    detect_ssh_incidents,
    validate_incident_claims,
)

DEFENCE_CORE_VERSION = "0.4.0"
DEFENCE_CORE_SCOPE = "defence_core_run"
_SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _risk_from_findings(findings: list[dict[str, Any]], chains: list[dict[str, Any]], qa_verdict: str) -> dict[str, Any]:
    if not findings and not chains:
        return {"risk_tier": "low", "risk_score": 10, "confidence": 0.9, "basis": "no_rule_findings"}
    max_sev = max(
        [_SEVERITY_RANK.get(str(f.get("severity", "low")).lower(), 1) for f in findings + chains],
        default=1,
    )
    score = min(100, 20 + max_sev * 18 + min(18, len(chains) * 9) + min(10, len(findings) * 2))
    if qa_verdict == "reject":
        confidence = 0.35
    elif chains:
        confidence = 0.9
    elif max_sev >= 4:
        confidence = 0.88
    else:
        confidence = 0.78
    tier = "critical" if max_sev == 4 else ("high" if max_sev == 3 else ("medium" if max_sev == 2 else "low"))
    return {"risk_tier": tier, "risk_score": score, "confidence": confidence, "basis": "deterministic_rule_and_chain_score"}


def _explain_with_optional_llm(
    *,
    risk: dict[str, Any],
    findings: list[dict[str, Any]],
    chains: list[dict[str, Any]],
    qa_verdict: str,
    use_llm: bool,
) -> dict[str, Any]:
    if not use_llm:
        return {
            "mode": "disabled",
            "provider": None,
            "model": None,
            "summary": (
                f"Deterministic core summary: {len(findings)} finding(s), {len(chains)} correlated chain(s), "
                f"risk={risk['risk_tier']} ({risk['risk_score']}/100), qa={qa_verdict}. Simulation-only."
            ),
        }

    pub = get_public_provider_status()
    active_key = pub.get("active_provider")
    cfg = get_runtime_provider_config(active_key) if active_key else {}
    runtime_provider = cfg.get("runtime_provider") or (
        "openai_compatible" if (active_key or "").startswith("custom_") else active_key
    )
    client = LlmProviderClient(
        provider=runtime_provider or None,
        api_key=cfg.get("api_key") or None,
        model=cfg.get("model") or None,
        ollama_url=cfg.get("base_url") if runtime_provider == "ollama" else None,
        base_url=cfg.get("base_url") if runtime_provider != "ollama" else None,
        timeout=15.0,
    )
    if not client.configured:
        return {
            "mode": "deterministic_fallback",
            "provider": client.provider or None,
            "model": client.model or None,
            "fallback_reason": "provider_not_configured",
            "summary": (
                f"No active LLM configured; deterministic assessment: {len(findings)} finding(s), "
                f"{len(chains)} chain(s), risk={risk['risk_tier']} ({risk['risk_score']}/100), qa={qa_verdict}."
            ),
        }
    try:
        max_tokens = max(32, min(512, int(os.getenv("PHANTOMNET_LLM_MAX_TOKENS_PER_CALL", "120"))))
    except ValueError:
        max_tokens = 120
    try:
        res = client.complete_chat(
            system_prompt=(
                "You are PhantomNet V0.4 defensive explainer. Input counts are from deterministic rules. "
                "Never override QA, policy, or approval. Never claim live blocking occurred. Reply in 2 sentences."
            ),
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Findings: {len(findings)}. Chains: {len(chains)}. "
                        f"Risk: {risk['risk_tier']} ({risk['risk_score']}/100). QA: {qa_verdict}."
                    ),
                }
            ],
            temperature=0.1,
            max_tokens=max_tokens,
        )
    except Exception:
        return {
            "mode": "deterministic_fallback",
            "provider": client.provider or None,
            "model": client.model or None,
            "fallback_reason": "llm_exception",
            "max_tokens_cap": max_tokens,
            "summary": (
                f"LLM failed; deterministic assessment: {len(findings)} finding(s), "
                f"{len(chains)} chain(s), risk={risk['risk_tier']} ({risk['risk_score']}/100), qa={qa_verdict}."
            ),
        }
    if res.ok and res.text:
        return {
            "mode": "llm",
            "provider": res.provider,
            "model": res.model,
            "latency_ms": res.latency_ms,
            "max_tokens_cap": max_tokens,
            "summary": scrub_sensitive_text(res.text.strip())[:600],
        }
    return {
        "mode": "deterministic_fallback",
        "provider": res.provider,
        "model": res.model,
        "fallback_reason": res.error_code or "provider_unavailable",
        "max_tokens_cap": max_tokens,
        "summary": (
            f"LLM unavailable ({res.error_code or 'fallback'}); deterministic assessment: "
            f"{len(findings)} finding(s), {len(chains)} chain(s), risk={risk['risk_tier']}, qa={qa_verdict}."
        ),
    }


def _dedupe_events(events: list[NormalizedTrafficEvent]) -> list[NormalizedTrafficEvent]:
    by_id: dict[str, NormalizedTrafficEvent] = {}
    for ev in events:
        by_id[ev.event_id] = ev
    return sorted(by_id.values(), key=lambda e: (e.timestamp, e.event_id))


async def run_unified_defence_core(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    events: list[NormalizedTrafficEvent],
    prior_events: list[NormalizedTrafficEvent] | None = None,
    actor: str = "defence_core",
    use_llm: bool = False,
    ssh_config: SshDetectionConfig | None = None,
    detector_config: IntrusionDetectorConfig | None = None,
    extra_claims: list[dict[str, Any]] | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Execute the single canonical V0.4 intelligence & governed proposal pipeline."""
    t_start = time.perf_counter()
    run_id = f"core-{uuid4().hex[:12]}"
    trace: list[dict[str, Any]] = []

    merged = _dedupe_events(list(prior_events or []) + list(events))
    events_by_id = {e.event_id: e for e in merged}
    trace.append({"stage": "normalize_and_dedupe", "status": "executed", "event_count": len(merged)})

    # 1. Unified deterministic detection + chain correlation
    ssh_out = detect_ssh_incidents(merged, config=ssh_config, extra_claims=extra_claims)
    chain_out = correlate_attack_chains(merged, ssh_config=ssh_config, config=detector_config)
    findings = list(chain_out["findings"])
    chains = list(chain_out["chains"])
    evidence_refs = sorted({eid for f in findings for eid in f.get("supporting_event_ids", []) if eid in events_by_id})
    trace.append({
        "stage": "detect_and_correlate",
        "status": "executed",
        "ssh_incidents": len(ssh_out["incidents"]),
        "web_findings": chain_out["web_finding_count"],
        "scan_findings": chain_out["scan_finding_count"],
        "exfil_findings": chain_out["exfil_finding_count"],
        "chains": len(chains),
    })

    # 2. Content-checked QA over all SSH & extra claims (rules always authoritative)
    all_claims = [c for inc in ssh_out["incidents"] for c in inc.get("claims", [])]
    if extra_claims and not ssh_out["incidents"]:
        all_claims.extend(extra_claims)
    if all_claims:
        qa = validate_incident_claims(all_claims, events_by_id, config=ssh_config)
    else:
        qa = {"verdict": "pass" if not findings else "evidence_linked", "accepted_claims": [], "rejected_claims": [], "accepted_count": 0, "rejected_count": 0}
    qa_verdict = str(qa["verdict"])
    trace.append({"stage": "qa_validation", "status": "executed", "verdict": qa_verdict, "rejected_count": qa["rejected_count"]})

    # 3. Deterministic risk scoring
    risk = _risk_from_findings(findings, chains, qa_verdict)
    trace.append({"stage": "risk_assessment", "status": "executed", "risk_tier": risk["risk_tier"], "risk_score": risk["risk_score"]})

    # 4. Governed proposals (simulation-only, human approval required)
    proposals: list[dict[str, Any]] = []
    if chains or findings:
        primary = chains[0] if chains else max(findings, key=lambda f: _SEVERITY_RANK.get(str(f.get("severity", "low")).lower(), 1))
        target = str(primary.get("source_id") or "unknown-source")
        ev_refs = list(primary.get("supporting_event_ids") or evidence_refs)[:25]
        eval_res = evaluate_containment_proposal(
            target=target,
            action_type="simulated_block_source",
            confidence=risk["confidence"],
            evidence_refs=ev_refs,
            ttl_seconds=(ssh_config or SshDetectionConfig()).proposal_ttl_seconds,
            require_hmac_ready=False,
        )
        proposals.append({
            **eval_res.to_dict(),
            "reason": f"Unified core proposal for {primary.get('label')} (risk={risk['risk_tier']}, qa={qa_verdict}).",
            "expiry_seconds": eval_res.ttl_seconds,
        })
    trace.append({"stage": "proposal_and_policy", "status": "executed", "proposal_count": len(proposals)})

    # 5. Optional bounded LLM explanation (cannot override QA, policy, or approval)
    explanation = _explain_with_optional_llm(
        risk=risk,
        findings=findings,
        chains=chains,
        qa_verdict=qa_verdict,
        use_llm=use_llm,
    )
    trace.append({"stage": "explanation", "status": "fallback" if explanation["mode"] == "deterministic_fallback" else ("executed" if explanation["mode"] == "llm" else "skipped"), "mode": explanation["mode"]})

    duration_ms = round((time.perf_counter() - t_start) * 1000.0, 3)
    result: dict[str, Any] = {
        "core_version": DEFENCE_CORE_VERSION,
        "run_id": run_id,
        "event_count": len(merged),
        "evidence_refs": evidence_refs,
        "findings": findings,
        "chains": chains,
        "password_spraying_status": ssh_out["password_spraying_status"],
        "injection_flagged_event_ids": ssh_out["injection_flagged_event_ids"],
        "qa": qa,
        "risk_assessment": risk,
        "proposals": proposals,
        "explanation": explanation,
        "approval": {
            "status": "awaiting_human_approval" if proposals else "no_action_needed",
            "requires_human_approval": bool(proposals),
            "can_self_approve": False,
        },
        "execution_trace": trace,
        "duration_ms": duration_ms,
        "created_at": _utc_iso(),
        "is_simulated": True,
        "enforcement_enabled": False,
        "enforcement_executed": False,
    }

    if persist:
        db.add(
            GraphNodeRow(
                tenant_id=tenant_id,
                graph_scope=DEFENCE_CORE_SCOPE,
                node_key=f"core:{run_id}",
                node_type="defence_core_run",
                label=f"Defence Core v{DEFENCE_CORE_VERSION} ({risk['risk_tier']})",
                evidence_ids=evidence_refs,
                attributes=result,
            )
        )
        await ExecutionEventRepository().append_event(
            db,
            tenant_id=tenant_id,
            actor=actor,
            action="defence_core.run_completed",
            message=f"Completed unified V0.4 defence core run {run_id} (risk={risk['risk_tier']}, qa={qa_verdict})",
            payload={"run_id": run_id, "finding_count": len(findings), "chain_count": len(chains), "enforcement_executed": False},
        )
        await db.commit()

    return result


async def list_defence_core_runs(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 20,
) -> list[dict[str, Any]]:
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == DEFENCE_CORE_SCOPE,
            GraphNodeRow.node_type == "defence_core_run",
        )
        .order_by(GraphNodeRow.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [dict(r.attributes or {}) for r in rows]
