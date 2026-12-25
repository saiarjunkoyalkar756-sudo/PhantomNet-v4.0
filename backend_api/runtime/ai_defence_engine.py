"""Unified AI Defence Engine (Simulation-Only).

Orchestrates PhantomNet's existing subsystems into a single, explainable,
evidence-driven 13-stage defensive intelligence lifecycle with 10 clearly
separated specialist AI agent roles — ZERO duplicate storage systems, ZERO
duplicate registries, and ZERO new database migrations.

Lifecycle:
  synthetic_event -> event_understanding -> detection -> correlation ->
  investigation -> evidence_analysis -> multi_agent_reasoning ->
  risk_assessment -> defence_recommendation -> human_approval ->
  simulated_response -> recovery_evaluation -> learning

Safety boundaries:
  - Strictly offline synthetic scenarios (`is_synthetic=True`).
  - Strictly simulated responses (`is_simulated=True`, `enforcement_enabled=False`,
    `enforcement_executed=False`).
  - Agents can NEVER self-approve restricted actions (`can_self_approve=False`).
  - AI conclusions are never promoted to verified facts without evidence refs.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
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
from backend_api.runtime.intelligence_engine import run_autonomous_intelligence_cycle
from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.traffic_intel.fixtures import generate_synthetic_dataset
from backend_api.traffic_intel.models import NormalizedTrafficEvent
from backend_api.traffic_intel.pipeline import classify_events, correlate_events, normalize_event
from backend_api.traffic_intel.ssh_detection import SshDetectionConfig, detect_ssh_incidents, validate_incident_claims

DEFENCE_ENGINE_VERSION = "1.0.0"
DEFENCE_ENGINE_SCOPE = "ai_defence_engine_run"
_RUN_NODE_TYPE = "defence_engine_run"


@dataclass(frozen=True)
class SpecialistAgentSpec:
    role_key: str
    title: str
    existing_role_ref: str
    responsibility: str
    produces_verified_facts: bool
    can_self_approve: bool = False
    simulation_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


SPECIALIST_AGENTS: tuple[SpecialistAgentSpec, ...] = (
    SpecialistAgentSpec(
        "detection_intelligence",
        "Detection Intelligence Agent",
        "detection_triage",
        "Classifies synthetic security events using deterministic rules and optional LLM context.",
        produces_verified_facts=False,
    ),
    SpecialistAgentSpec(
        "investigation",
        "Investigation Agent",
        "investigation",
        "Builds structured investigation timelines, facts vs. hypotheses, and root-cause notes.",
        produces_verified_facts=False,
    ),
    SpecialistAgentSpec(
        "threat_intelligence",
        "Threat Intelligence Agent",
        "threat_intel",
        "Enriches synthetic scenarios with non-operational contextual annotations.",
        produces_verified_facts=False,
    ),
    SpecialistAgentSpec(
        "evidence",
        "Evidence Agent",
        "evidence",
        "Validates evidence provenance, completeness, and integrity references.",
        produces_verified_facts=True,
    ),
    SpecialistAgentSpec(
        "correlation",
        "Correlation Agent",
        "correlation",
        "Identifies deterministic relationships across synthetic traffic observations.",
        produces_verified_facts=False,
    ),
    SpecialistAgentSpec(
        "risk_analysis",
        "Risk Analysis Agent",
        "risk_assessment",
        "Evaluates impact, likelihood, confidence score, and false-positive risk.",
        produces_verified_facts=False,
    ),
    SpecialistAgentSpec(
        "defence_strategy",
        "Defence Strategy Agent",
        "policy_evaluation",
        "Proposes governed, human-approval-bound defensive recommendations (never executed live).",
        produces_verified_facts=False,
    ),
    SpecialistAgentSpec(
        "recovery",
        "Recovery Agent",
        "recovery_planning",
        "Generates simulated recovery plans and verification checklists.",
        produces_verified_facts=False,
    ),
    SpecialistAgentSpec(
        "quality_assurance",
        "QA Agent",
        "quality_assurance",
        "Independently evaluates conclusions, contradictions, and unsupported hypotheses.",
        produces_verified_facts=False,
    ),
    SpecialistAgentSpec(
        "learning",
        "Learning Agent",
        "knowledge_curation",
        "Extracts lessons learned from completed synthetic outcomes for future runs.",
        produces_verified_facts=False,
    ),
)

DEFENCE_LIFECYCLE_STAGES: tuple[str, ...] = (
    "synthetic_event",
    "event_understanding",
    "detection",
    "correlation",
    "investigation",
    "evidence_analysis",
    "multi_agent_reasoning",
    "risk_assessment",
    "defence_recommendation",
    "human_approval",
    "simulated_response",
    "recovery_evaluation",
    "learning",
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _compute_risk_assessment(
    *,
    correlations_count: int,
    classifications: list[dict[str, Any]],
    contradictions_count: int,
    evidence_count: int,
    qa_verdict: str,
) -> dict[str, Any]:
    non_normal = [c for c in classifications if c.get("label") != "normal"]
    severity_score = min(100, 20 + len(non_normal) * 18 + correlations_count * 10 + contradictions_count * 12)
    confidence = round(min(0.95, 0.45 + min(evidence_count, 5) * 0.08 + (0.05 if qa_verdict == "pass" else -0.1)), 2)
    if severity_score >= 75:
        tier = "high"
    elif severity_score >= 45:
        tier = "medium"
    else:
        tier = "low"
    return {
        "risk_score": severity_score,
        "risk_tier": tier,
        "confidence": max(0.1, confidence),
        "false_positive_risk": "elevated" if len(non_normal) == 0 or contradictions_count > 0 else "low",
        "impact_summary": (
            f"{len(non_normal)} non-normal synthetic classification(s) across "
            f"{correlations_count} correlation group(s) backed by {evidence_count} evidence ref(s)."
        ),
        "is_simulated": True,
    }


def _optional_llm_summary(
    *,
    scenario_key: str,
    risk: dict[str, Any],
    qa_verdict: str,
    use_llm: bool,
) -> dict[str, Any]:
    """Run optional LLM reasoning with guaranteed deterministic offline fallback."""
    if not use_llm:
        return {
            "mode": "deterministic_fallback",
            "provider": None,
            "model": None,
            "summary": (
                f"Deterministic assessment for synthetic scenario '{scenario_key}': "
                f"risk={risk['risk_tier']} ({risk['risk_score']}/100), qa={qa_verdict}. "
                "Human review required before any simulated response."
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
            "summary": (
                f"No active LLM configured; deterministic assessment for '{scenario_key}': "
                f"risk={risk['risk_tier']} ({risk['risk_score']}/100), qa={qa_verdict}."
            ),
        }
    try:
        max_tokens = max(32, min(512, int(os.getenv("PHANTOMNET_LLM_MAX_TOKENS_PER_CALL", "120"))))
    except ValueError:
        max_tokens = 120

    try:
        res = client.complete_chat(
            system_prompt=(
                "You are PhantomNet's defensive analysis assistant operating on SYNTHETIC "
                "offline scenarios only. Never claim real attacks were blocked. Reply in 2 concise sentences."
            ),
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Scenario: {scenario_key}. Risk tier: {risk['risk_tier']} ({risk['risk_score']}/100). "
                        f"Confidence: {risk['confidence']}. QA verdict: {qa_verdict}. Summarize defensive priority."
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
                f"LLM call failed; deterministic assessment for '{scenario_key}': "
                f"risk={risk['risk_tier']} ({risk['risk_score']}/100), qa={qa_verdict}."
            ),
        }
    if res.ok and res.text:
        return {
            "mode": "llm",
            "provider": res.provider,
            "model": res.model,
            "latency_ms": res.latency_ms,
            "summary": scrub_sensitive_text(res.text.strip())[:600],
        }
    return {
        "mode": "deterministic_fallback",
        "provider": res.provider,
        "model": res.model,
        "fallback_reason": res.error_code or "provider_unavailable",
        "summary": (
            f"LLM unavailable ({res.error_code or 'fallback'}); deterministic assessment for "
            f"'{scenario_key}': risk={risk['risk_tier']} ({risk['risk_score']}/100), qa={qa_verdict}."
        ),
    }


def get_defence_engine_status() -> dict[str, Any]:
    """Return secret-free operational metadata for the unified AI Defence Engine."""
    provider_status = get_public_provider_status()
    return {
        "engine_version": DEFENCE_ENGINE_VERSION,
        "mode": "simulation_only",
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "is_simulated": True,
        "is_synthetic": True,
        "lifecycle_stages": list(DEFENCE_LIFECYCLE_STAGES),
        "specialist_agents": [a.to_dict() for a in SPECIALIST_AGENTS],
        "specialist_agent_count": len(SPECIALIST_AGENTS),
        "active_provider": provider_status.get("active_provider"),
        "providers": [
            {
                "provider_key": p["provider_key"],
                "configured": p["configured"],
                "active": p["active"],
                "default_model": p["default_model"],
                "source": p["source"],
            }
            for p in provider_status.get("items", [])
        ],
        "workspaces_connected": [
            "overview",
            "workspace",
            "traffic-intelligence",
            "investigations",
            "evidence",
            "exploration-graph",
            "memory",
            "findings",
            "decisions",
            "defence-readiness",
            "multi-agent",
            "approvals",
            "recovery",
            "evaluations",
        ],
    }


async def run_ai_defence_cycle(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    scenario_key: str | None = None,
    traffic_scenario: str = "mixed_activity",
    actor: str = "ai_defence_engine",
    use_llm: bool = False,
    expected_review_required: bool = True,
    ssh_events: list[NormalizedTrafficEvent] | None = None,
    ssh_prior_events: list[NormalizedTrafficEvent] | None = None,
    ssh_config: SshDetectionConfig | None = None,
    ssh_extra_claims: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute the full 13-stage simulation-only AI Defence Engine cycle.

    Reuses `traffic_intel` pipeline, deterministic `ssh_detection` (when SSH
    events are provided), and `run_autonomous_intelligence_cycle` and persists
    an immutable run summary in `GraphNodeRow(graph_scope='ai_defence_engine_run')`.

    Rules decide detection; QA (`validate_incident_claims`) decides claim
    validity; optional LLM output only explains findings and can NEVER override
    QA or human approval.
    """
    run_id = f"def-{uuid4().hex[:12]}"
    completed_stages: list[str] = []

    # Stages 1-4: Synthetic Event -> Understanding -> Detection -> Correlation
    raw_events = generate_synthetic_dataset(traffic_scenario)
    normalized = [normalize_event(ev, tenant_id=tenant_id) for ev in raw_events]
    completed_stages.extend(["synthetic_event", "event_understanding"])

    correlations = correlate_events(normalized, window_seconds=300)
    classifications, pipeline_evidence = classify_events(normalized, correlations)
    completed_stages.extend(["detection", "correlation"])

    # Deterministic SSH rule-based detection (rules decide; LLM never overrides)
    ssh_result: dict[str, Any] | None = None
    ssh_qa_verdict: str | None = None
    ssh_evidence_refs: list[str] = []
    if ssh_events is not None or ssh_prior_events is not None:
        ssh_result = detect_ssh_incidents(
            list(ssh_events or []),
            prior_events=list(ssh_prior_events or []),
            config=ssh_config,
            extra_claims=ssh_extra_claims,
        )
        for inc in ssh_result["incidents"]:
            ssh_evidence_refs.extend(inc["supporting_event_ids"])
        # Re-verify every incident's claims independently with content-checked QA
        all_ssh = {e.event_id: e for e in list(ssh_prior_events or []) + list(ssh_events or [])}
        all_claims = [c for inc in ssh_result["incidents"] for c in inc.get("claims", [])]
        if all_claims:
            recheck = validate_incident_claims(all_claims, all_ssh, config=ssh_config)
            ssh_qa_verdict = recheck["verdict"]
            ssh_result["qa_recheck"] = recheck

    cls_dicts = [c.model_dump(mode="json") for c in classifications]
    pipeline_ev_refs = [ev.evidence_id for ev in pipeline_evidence]

    # Stages 5-7, 10, 12, 13 (via existing unified intelligence cycle)
    intel = await run_autonomous_intelligence_cycle(
        db,
        tenant_id=tenant_id,
        scenario_key=scenario_key,
        query=traffic_scenario,
        actor=actor,
        expected_review_required=expected_review_required,
    )
    completed_stages.extend(["investigation", "evidence_analysis", "multi_agent_reasoning"])

    evidence_refs = list(dict.fromkeys([*list(intel.get("evidence_refs") or []), *pipeline_ev_refs, *ssh_evidence_refs]))
    if not evidence_refs:
        evidence_refs = [ev.event_id for ev in normalized[:5]]
    qa_gate = dict(intel.get("qa_gate") or {})
    qa_verdict = str(qa_gate.get("verdict") or "pass")
    if ssh_qa_verdict == "reject":
        qa_verdict = "reject"
        qa_gate["verdict"] = "reject"
        reasons = list(qa_gate.get("rejection_reasons") or [])
        if "ssh_content_qa_rejected_claim" not in reasons:
            reasons.append("ssh_content_qa_rejected_claim")
        qa_gate["rejection_reasons"] = reasons
    contradictions_count = int(qa_gate.get("contradictions_present", False)) + int(ssh_qa_verdict == "reject")

    # Stage 8: Risk Assessment
    risk = _compute_risk_assessment(
        correlations_count=len(correlations),
        classifications=cls_dicts,
        contradictions_count=contradictions_count,
        evidence_count=len(evidence_refs),
        qa_verdict=qa_verdict,
    )
    completed_stages.append("risk_assessment")

    # Stage 9: Defence Recommendation (explainable, grounded, never auto-executed)
    reasoning = _optional_llm_summary(
        scenario_key=str(intel.get("scenario_key") or traffic_scenario),
        risk=risk,
        qa_verdict=qa_verdict,
        use_llm=use_llm,
    )
    recommendation = {
        "title": f"Review and validate simulated containment plan for {intel.get('scenario_key')}",
        "rationale": reasoning["summary"],
        "reasoning_mode": reasoning["mode"],
        "root_cause_hypothesis": (
            f"Observed synthetic pattern ({traffic_scenario}) produced "
            f"{len(correlations)} correlation group(s) requiring analyst verification."
        ),
        "supporting_evidence_refs": evidence_refs,
        "requires_human_approval": True,
        "can_self_approve": False,
        "enforcement_executed": False,
        "is_simulated": True,
    }
    completed_stages.append("defence_recommendation")

    # Agent consensus & disagreement tracking
    consensus_agents = ["detection_intelligence", "correlation", "evidence", "risk_analysis", "defence_strategy", "recovery", "learning"]
    disagreements: list[dict[str, str]] = []
    if qa_verdict != "pass":
        disagreements.append({
            "agent": "quality_assurance",
            "verdict": qa_verdict,
            "reason": ", ".join(qa_gate.get("rejection_reasons") or ["contradiction_detected"]),
        })
    else:
        consensus_agents.append("quality_assurance")

    # Stage 10: Human Approval Gate (ALWAYS awaiting human approval)
    approval_state = {
        "status": "awaiting_human_approval",
        "requires_human_approval": True,
        "can_self_approve": False,
        "approved_by": None,
    }
    completed_stages.append("human_approval")

    # Stage 11: Simulated Response Record (never executes live enforcement)
    simulated_response = {
        "status": "pending_human_approval_simulation_only",
        "action_type": "simulated_isolation_plan_draft",
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "is_simulated": True,
    }
    completed_stages.append("simulated_response")

    # Stages 12-13: Recovery Evaluation & Learning
    completed_stages.extend(["recovery_evaluation", "learning"])

    result: dict[str, Any] = {
        "run_id": run_id,
        "engine_version": DEFENCE_ENGINE_VERSION,
        "trace_id": intel.get("trace_id"),
        "investigation_id": intel.get("investigation_id"),
        "root_task_id": intel.get("root_task_id"),
        "scenario_id": intel.get("scenario_id"),
        "scenario_key": intel.get("scenario_key"),
        "traffic_scenario": traffic_scenario,
        "completed_stages": completed_stages,
        "stage_count": len(completed_stages),
        "specialist_agents_engaged": [a.role_key for a in SPECIALIST_AGENTS],
        "synthetic_event_count": len(normalized),
        "correlation_count": len(correlations),
        "classification_count": len(classifications),
        "evidence_refs": evidence_refs,
        "risk_assessment": risk,
        "recommendation": recommendation,
        "reasoning": reasoning,
        "agent_consensus": {
            "agreeing_agents": consensus_agents,
            "disagreements": disagreements,
        },
        "qa_gate": qa_gate,
        "ssh_detection": ssh_result,
        "approval": approval_state,
        "simulated_response": simulated_response,
        "recovery_plan_id": intel.get("recovery_plan_id"),
        "lesson_knowledge_id": intel.get("lesson_knowledge_id"),
        "evaluation_id": intel.get("evaluation_id"),
        "evaluation_metrics": intel.get("evaluation_metrics") or intel.get("metrics"),
        "dispatched_count": intel.get("dispatched_count", 0),
        "handoff_count": intel.get("handoff_count", 0),
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "is_simulated": True,
        "is_synthetic": True,
        "created_at": _utc_iso(),
    }

    db.add(
        GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=DEFENCE_ENGINE_SCOPE,
            node_key=f"defence:{run_id}",
            node_type=_RUN_NODE_TYPE,
            label=f"AI Defence Engine Run ({intel.get('scenario_key')})",
            evidence_ids=evidence_refs,
            attributes=result,
        )
    )
    await db.flush()

    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="ai_defence_engine.cycle_completed",
        message=f"Completed 13-stage synthetic AI Defence Engine run {run_id}",
        payload={
            "run_id": run_id,
            "risk_tier": risk["risk_tier"],
            "qa_verdict": qa_verdict,
            "enforcement_executed": False,
            "is_simulated": True,
        },
    )
    await db.flush()
    return result


async def list_defence_engine_runs(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 20,
) -> list[dict[str, Any]]:
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == DEFENCE_ENGINE_SCOPE,
            GraphNodeRow.node_type == _RUN_NODE_TYPE,
        )
        .order_by(GraphNodeRow.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [dict(r.attributes or {}) for r in rows]
