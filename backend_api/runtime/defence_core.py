"""PhantomNet V0.4 — Unified Intelligence & Autonomous Defence Core.

Connects ALL 9 existing specialist agents (`NETWORK_SPECIALIST_AGENTS`) through
one canonical orchestration layer (`UnifiedSecurityIntelligenceEngine` /
`run_unified_defence_core`) with:
  - Shared `investigation_id` and `investigation_context`
  - Structured per-agent results (`agent_id`, `execution_id`, `investigation_id`,
    `status`, `findings`, `evidence_references`, `confidence`, `limitations`,
    `reasoning_summary`, `duration_ms`, `provider`, `model`, `fallback_used`)
  - Explicit agent-to-agent `agent_handoffs` records
  - Duplicate-dispatch prevention and partial-failure isolation
  - Unified deterministic detection (SSH, web, port scan, exfil, attack chains)
  - Content-checked QA gate (`validate_incident_claims()`)
  - Governed proposals (`evaluate_containment_proposal()`)
  - Optional bounded LLM explanation (cannot override QA, policy, or approval)

Safety invariants (hard-coded):
  - `enforcement_enabled=False`
  - `enforcement_executed=False`
  - `is_simulated=True`
  - `can_self_approve=False`
  - Zero live adapter calls, zero packet capture, zero DB migrations.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any, Callable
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
from backend_api.traffic_intel.network_intelligence import (
    analyze_dns_metadata,
    analyze_network_behaviour,
    analyze_protocol_metadata,
    build_network_topology,
    compute_traffic_analytics,
    evaluate_data_quality,
)
from backend_api.traffic_intel.ssh_detection import (
    SshDetectionConfig,
    detect_ssh_incidents,
    validate_incident_claims,
)

DEFENCE_CORE_VERSION = "0.4.1"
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
            "fallback_used": False,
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
            "fallback_used": True,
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
            "fallback_used": True,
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
            "fallback_used": False,
            "latency_ms": res.latency_ms,
            "max_tokens_cap": max_tokens,
            "summary": scrub_sensitive_text(res.text.strip())[:600],
        }
    return {
        "mode": "deterministic_fallback",
        "provider": res.provider,
        "model": res.model,
        "fallback_used": True,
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


def _execute_agent(
    *,
    agent_id: str,
    investigation_id: str,
    dispatched: set[str],
    fn: Callable[[], dict[str, Any]],
    fallback_evidence_refs: list[str],
    provider: str | None = None,
    model: str | None = None,
    execution_mode: str = "deterministic_rule",
    fallback_used: bool = False,
) -> dict[str, Any]:
    """Run one specialist agent with duplicate-dispatch guard & partial-failure isolation."""
    exec_id = f"exec-{agent_id}-{uuid4().hex[:8]}"
    if agent_id in dispatched:
        return {
            "agent_id": agent_id,
            "execution_id": exec_id,
            "investigation_id": investigation_id,
            "status": "skipped",
            "execution_mode": "skipped",
            "findings": [],
            "evidence_references": [],
            "confidence": 0.0,
            "limitations": ["duplicate_dispatch_prevented"],
            "reasoning_summary": f"Skipped duplicate dispatch of agent '{agent_id}'.",
            "duration_ms": 0.0,
            "provider": None,
            "model": None,
            "fallback_used": False,
        }
    dispatched.add(agent_id)
    t0 = time.perf_counter()
    try:
        out = fn()
        dur = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "agent_id": agent_id,
            "execution_id": exec_id,
            "investigation_id": investigation_id,
            "status": "completed",
            "execution_mode": execution_mode,
            "findings": list(out.get("findings") or []),
            "evidence_references": list(out.get("evidence_references") or fallback_evidence_refs),
            "confidence": float(out.get("confidence", 0.8)),
            "limitations": list(out.get("limitations") or []),
            "reasoning_summary": str(out.get("reasoning_summary") or ""),
            "duration_ms": dur,
            "provider": provider,
            "model": model,
            "fallback_used": fallback_used,
            "data": out.get("data"),
        }
    except Exception as exc:
        dur = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "agent_id": agent_id,
            "execution_id": exec_id,
            "investigation_id": investigation_id,
            "status": "failed",
            "execution_mode": "failed",
            "findings": [],
            "evidence_references": [],
            "confidence": 0.0,
            "limitations": [f"agent_exception:{type(exc).__name__}:{str(exc)[:120]}"],
            "reasoning_summary": f"Agent '{agent_id}' failed; other agents preserved.",
            "duration_ms": dur,
            "provider": provider,
            "model": model,
            "fallback_used": False,
        }


def _record_handoff(
    handoffs: list[dict[str, Any]],
    *,
    investigation_id: str,
    from_agent: str,
    to_agent: str,
    evidence_references: list[str],
    summary: str,
) -> None:
    handoffs.append({
        "handoff_id": f"ho-{uuid4().hex[:10]}",
        "investigation_id": investigation_id,
        "from_agent": from_agent,
        "to_agent": to_agent,
        "evidence_references": list(evidence_references[:25]),
        "summary": summary,
        "timestamp": _utc_iso(),
    })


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
    """Execute the unified V0.4 9-agent intelligence & governed proposal pipeline."""
    t_start = time.perf_counter()
    run_id = f"core-{uuid4().hex[:12]}"
    investigation_id = f"inv-core-{uuid4().hex[:10]}"
    dispatched: set[str] = set()
    agent_results: list[dict[str, Any]] = []
    handoffs: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []

    merged = _dedupe_events(list(prior_events or []) + list(events))
    events_by_id = {e.event_id: e for e in merged}
    all_event_ids = [e.event_id for e in merged]
    data_quality = evaluate_data_quality(merged)

    shared_context: dict[str, Any] = {
        "investigation_id": investigation_id,
        "tenant_id": str(tenant_id),
        "event_count": len(merged),
        "data_quality": data_quality,
        "is_synthetic": True,
        "enforcement_enabled": False,
    }
    trace.append({"stage": "normalize_and_dedupe", "status": "executed", "event_count": len(merged)})

    # Agents 1-5: Specialized Network Intelligence Agents
    a_traffic = _execute_agent(
        agent_id="network_traffic",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=all_event_ids[:25],
        fn=lambda: (lambda d: {
            "data": d,
            "findings": [],
            "confidence": 0.9,
            "reasoning_summary": f"Analyzed {d.get('total_events', len(merged))} normalized event(s) across traffic windows.",
        })(compute_traffic_analytics(merged)),
    )
    agent_results.append(a_traffic)

    a_behaviour = _execute_agent(
        agent_id="traffic_behaviour",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=all_event_ids[:25],
        fn=lambda: (lambda bf: {
            "data": bf,
            "findings": bf,
            "confidence": 0.78 if bf else 0.9,
            "limitations": ["deterministic_synthetic_baseline_only"],
            "reasoning_summary": f"Identified {len(bf)} behavioural deviation(s) against synthetic baseline.",
        })(analyze_network_behaviour(merged, tenant_id=tenant_id)),
    )
    agent_results.append(a_behaviour)
    _record_handoff(handoffs, investigation_id=investigation_id, from_agent="network_traffic", to_agent="traffic_behaviour", evidence_references=all_event_ids, summary="Normalized traffic summary handed to behaviour baseline agent.")

    a_dns = _execute_agent(
        agent_id="dns_intelligence",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=all_event_ids[:25],
        fn=lambda: (lambda d: {
            "data": d,
            "findings": [],
            "confidence": 0.85,
            "reasoning_summary": f"Analyzed DNS metadata (queries={d.get('total_queries', 0)}, nxdomain={d.get('nxdomain_count', 0)}).",
        })(analyze_dns_metadata(merged)),
    )
    agent_results.append(a_dns)

    a_proto = _execute_agent(
        agent_id="protocol_intelligence",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=all_event_ids[:25],
        fn=lambda: (lambda d: {
            "data": d,
            "findings": [],
            "confidence": 0.85,
            "limitations": ["metadata_only_no_payload_inspection"],
            "reasoning_summary": "Summarized TCP/UDP/HTTP/TLS metadata distributions (no encrypted payload inspection).",
        })(analyze_protocol_metadata(merged)),
    )
    agent_results.append(a_proto)

    a_topo = _execute_agent(
        agent_id="network_topology",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=all_event_ids[:25],
        fn=lambda: (lambda d: {
            "data": d,
            "findings": [],
            "confidence": 0.88,
            "reasoning_summary": f"Built evidence-backed topology ({len(d.get('nodes', []))} nodes, {len(d.get('edges', []))} edges).",
        })(build_network_topology(merged)),
    )
    agent_results.append(a_topo)

    # Agent 6: Threat Correlation Intelligence (SSH, web, scan, exfil, chains)
    ssh_out = detect_ssh_incidents(merged, config=ssh_config, extra_claims=extra_claims)
    chain_out = correlate_attack_chains(merged, ssh_config=ssh_config, config=detector_config)
    findings = list(chain_out["findings"])
    chains = list(chain_out["chains"])
    evidence_refs = sorted({eid for f in findings for eid in f.get("supporting_event_ids", []) if eid in events_by_id})

    a_corr = _execute_agent(
        agent_id="network_correlation",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=evidence_refs,
        fn=lambda: {
            "findings": chains or findings,
            "evidence_references": evidence_refs,
            "confidence": 0.9 if chains else (0.8 if findings else 0.9),
            "reasoning_summary": f"Correlated {len(findings)} finding(s) into {len(chains)} multi-stage attack chain(s).",
        },
    )
    agent_results.append(a_corr)
    _record_handoff(handoffs, investigation_id=investigation_id, from_agent="traffic_behaviour", to_agent="network_correlation", evidence_references=evidence_refs, summary="Behaviour & domain signals handed to cross-domain correlation.")
    trace.append({
        "stage": "detect_and_correlate",
        "status": "executed",
        "ssh_incidents": len(ssh_out["incidents"]),
        "web_findings": chain_out["web_finding_count"],
        "scan_findings": chain_out["scan_finding_count"],
        "exfil_findings": chain_out["exfil_finding_count"],
        "chains": len(chains),
    })

    # Agent 7: Threat Investigation Intelligence (ordered timeline + missing context)
    timeline = [
        {"event_id": e.event_id, "timestamp": e.timestamp, "source_id": e.source_id, "destination_id": e.destination_id, "protocol": e.protocol_label}
        for e in merged
        if not evidence_refs or e.event_id in set(evidence_refs)
    ]
    missing_context = []
    if ssh_out["password_spraying_status"] == "unavailable_missing_account_token_hmac_key":
        missing_context.append("account_token_hmac_key_missing_spray_detection_unavailable")
    a_inv = _execute_agent(
        agent_id="network_investigation",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=evidence_refs,
        fn=lambda: {
            "data": {"timeline": timeline, "missing_context": missing_context},
            "findings": findings,
            "evidence_references": evidence_refs,
            "confidence": 0.86 if not missing_context else 0.7,
            "limitations": missing_context,
            "reasoning_summary": f"Constructed ordered timeline of {len(timeline)} evidence-linked event(s).",
        },
    )
    agent_results.append(a_inv)
    _record_handoff(handoffs, investigation_id=investigation_id, from_agent="network_correlation", to_agent="network_investigation", evidence_references=evidence_refs, summary="Correlated findings handed to investigation timeline agent.")

    # Agent 9 QA runs content checks before finalizing risk confidence
    all_claims = [c for inc in ssh_out["incidents"] for c in inc.get("claims", [])]
    if extra_claims and not ssh_out["incidents"]:
        all_claims.extend(extra_claims)
    if all_claims:
        qa = validate_incident_claims(all_claims, events_by_id, config=ssh_config)
    else:
        qa = {"verdict": "pass" if not findings else "evidence_linked", "accepted_claims": [], "rejected_claims": [], "accepted_count": 0, "rejected_count": 0}
    qa_verdict = str(qa["verdict"])

    # Agent 8: Risk Assessment Intelligence (separates severity from confidence)
    risk = _risk_from_findings(findings, chains, qa_verdict)
    a_risk = _execute_agent(
        agent_id="network_risk_assessment",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=evidence_refs,
        fn=lambda: {
            "data": risk,
            "findings": [],
            "evidence_references": evidence_refs,
            "confidence": risk["confidence"],
            "reasoning_summary": f"Risk tier={risk['risk_tier']} ({risk['risk_score']}/100), confidence={risk['confidence']}.",
        },
    )
    agent_results.append(a_risk)
    _record_handoff(handoffs, investigation_id=investigation_id, from_agent="network_investigation", to_agent="network_risk_assessment", evidence_references=evidence_refs, summary="Investigation timeline handed to deterministic risk assessment.")
    trace.append({"stage": "risk_assessment", "status": "executed", "risk_tier": risk["risk_tier"], "risk_score": risk["risk_score"]})

    # Governed proposals (simulation-only, human approval required)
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

    # Optional bounded LLM explanation (cannot override QA, policy, or approval)
    explanation = _explain_with_optional_llm(
        risk=risk,
        findings=findings,
        chains=chains,
        qa_verdict=qa_verdict,
        use_llm=use_llm,
    )

    # Agent 9: Defence Strategy & QA Intelligence
    qa_mode = explanation["mode"] if explanation["mode"] in {"llm", "deterministic_fallback"} else "deterministic_rule"
    a_qa = _execute_agent(
        agent_id="network_qa",
        investigation_id=investigation_id,
        dispatched=dispatched,
        fallback_evidence_refs=evidence_refs,
        provider=explanation.get("provider"),
        model=explanation.get("model"),
        execution_mode=qa_mode,
        fallback_used=bool(explanation.get("fallback_used")),
        fn=lambda: {
            "data": qa,
            "findings": qa.get("rejected_claims", []),
            "evidence_references": evidence_refs,
            "confidence": 1.0 if qa_verdict == "pass" else 0.5,
            "limitations": [f"qa_rejected:{qa['rejected_count']}"] if qa["rejected_count"] else [],
            "reasoning_summary": f"QA verdict={qa_verdict} (accepted={qa['accepted_count']}, rejected={qa['rejected_count']}).",
        },
    )
    agent_results.append(a_qa)
    _record_handoff(handoffs, investigation_id=investigation_id, from_agent="network_risk_assessment", to_agent="network_qa", evidence_references=evidence_refs, summary="Risk & proposal handed to independent QA gate.")
    trace.append({"stage": "qa_validation", "status": "executed", "verdict": qa_verdict, "rejected_count": qa["rejected_count"]})
    trace.append({"stage": "explanation", "status": "fallback" if explanation["mode"] == "deterministic_fallback" else ("executed" if explanation["mode"] == "llm" else "skipped"), "mode": explanation["mode"]})

    duration_ms = round((time.perf_counter() - t_start) * 1000.0, 3)
    result: dict[str, Any] = {
        "core_version": DEFENCE_CORE_VERSION,
        "run_id": run_id,
        "investigation_id": investigation_id,
        "shared_context": shared_context,
        "event_count": len(merged),
        "evidence_refs": evidence_refs,
        "findings": findings,
        "chains": chains,
        "password_spraying_status": ssh_out["password_spraying_status"],
        "injection_flagged_event_ids": ssh_out["injection_flagged_event_ids"],
        "agent_count": len(agent_results),
        "agent_results": agent_results,
        "agent_handoffs": handoffs,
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
            message=f"Completed unified V0.4 9-agent run {run_id} (risk={risk['risk_tier']}, qa={qa_verdict})",
            payload={"run_id": run_id, "investigation_id": investigation_id, "agent_count": len(agent_results), "handoff_count": len(handoffs), "enforcement_executed": False},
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
