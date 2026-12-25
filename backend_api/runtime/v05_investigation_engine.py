"""PhantomNet V0.5 — Advanced Threat Intelligence & Investigation Engine.

Builds on V0.4.1's 9-agent `run_unified_defence_core()` without duplicating
storage, detectors, or agent orchestration:
  1. Temporal event correlation & chronological attack-chain reconstruction.
  2. Evidence intelligence graph (`nodes`/`edges` compatible with D3 `InteractiveGraphCanvas`).
  3. Contradiction & false-positive analysis.
  4. Explainable risk breakdown (severity, confidence, evidence completeness, uncertainty).
  5. Persistent evidence-linked investigation report (`GraphNodeRow(graph_scope="v05_investigation_report")`).

Safety invariants (hard-coded):
  - Offline synthetic fixtures and sanitized exported records only.
  - `enforcement_enabled=False`, `enforcement_executed=False`, `is_simulated=True`, `can_self_approve=False`.
  - Zero live adapter calls, zero live threat-feed collection, zero DB migrations.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.defence_core import run_unified_defence_core
from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.traffic_intel.models import NormalizedTrafficEvent

V05_ENGINE_VERSION = "0.5.0"
V05_REPORT_SCOPE = "v05_investigation_report"

_STAGE_LABELS: dict[str, str] = {
    "reconnaissance": "Reconnaissance (synthetic label)",
    "initial_access_web": "Web Probing / Initial Access Indicator (synthetic label)",
    "credential_access": "Credential Access Indicator (synthetic label)",
    "exfiltration": "Unusual Outbound Transfer Indicator (synthetic label)",
}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _safe_parse_ts(value: Any) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_attack_chain_reconstruction(
    events: list[NormalizedTrafficEvent],
    findings: list[dict[str, Any]],
    chains: list[dict[str, Any]],
) -> dict[str, Any]:
    """Chronologically reconstruct temporal correlation & attack-chain stages.

    Handles missing or malformed timestamps without crashing (sorting them last
    and recording `timestamp_warnings`).
    """
    parsed_pairs = [(e, _safe_parse_ts(e.timestamp)) for e in events]
    ordered_pairs = sorted(
        parsed_pairs,
        key=lambda p: (p[1] is None, p[1] or datetime.max.replace(tzinfo=timezone.utc), p[0].event_id),
    )
    evidence_ids = {eid for f in findings for eid in f.get("supporting_event_ids", [])}
    relevant_pairs = [p for p in ordered_pairs if p[0].event_id in evidence_ids] if evidence_ids else ordered_pairs[:25]

    timeline: list[dict[str, Any]] = []
    timestamp_warnings: list[str] = []
    prev_dt: datetime | None = None
    for ev, cur_dt in relevant_pairs:
        if cur_dt is None:
            timestamp_warnings.append(ev.event_id)
            delta: float | None = None
        else:
            delta = round((cur_dt - prev_dt).total_seconds(), 2) if prev_dt is not None else 0.0
            prev_dt = cur_dt
        timeline.append({
            "event_id": ev.event_id,
            "timestamp": ev.timestamp or None,
            "timestamp_valid": cur_dt is not None,
            "delta_seconds": delta,
            "source_id": ev.source_id,
            "destination_id": ev.destination_id,
            "protocol": ev.protocol_label,
            "outcome": (ev.metadata or {}).get("outcome") or (ev.metadata or {}).get("firewall_action") or ev.event_category,
            "provenance": ev.provenance,
        })

    reconstructed_stages: list[dict[str, Any]] = []
    for ch in chains:
        for st in ch.get("stages", []):
            stage_findings = [f for f in findings if f.get("stage") == st and f.get("source_id") == ch.get("source_id")]
            reconstructed_stages.append({
                "chain_id": ch["chain_id"],
                "stage": st,
                "label": _STAGE_LABELS.get(st, st),
                "source_id": ch["source_id"],
                "finding_ids": [f["finding_id"] for f in stage_findings],
                "supporting_event_ids": sorted({eid for f in stage_findings for eid in f.get("supporting_event_ids", [])}),
            })

    valid_dts = [dt for _, dt in relevant_pairs if dt is not None]
    total_span = round((valid_dts[-1] - valid_dts[0]).total_seconds(), 2) if len(valid_dts) >= 2 else 0.0
    return {
        "timeline": timeline,
        "event_count": len(timeline),
        "total_span_seconds": total_span,
        "timestamp_warnings": timestamp_warnings,
        "chain_count": len(chains),
        "reconstructed_stages": reconstructed_stages,
        "is_synthetic_hypothesis": True,
    }


def build_evidence_intelligence_graph(
    *,
    investigation_id: str,
    events: list[NormalizedTrafficEvent],
    findings: list[dict[str, Any]],
    chains: list[dict[str, Any]],
    agent_results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build provenance-aware graph (`nodes`, `edges`) for `InteractiveGraphCanvas`."""
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    events_by_id = {e.event_id: e for e in events}

    def _add_node(nid: str, label: str, ntype: str, **meta: Any) -> None:
        if nid not in nodes:
            nodes[nid] = {"id": nid, "label": label, "type": ntype, "meta": meta}

    _add_node(investigation_id, investigation_id, "investigation", is_simulated=True)

    for f in findings:
        fid = f["finding_id"]
        _add_node(fid, f["label"], "finding", severity=f.get("severity"), stage=f.get("stage"))
        edges.append({"source": investigation_id, "target": fid, "label": "contains_finding", "relation_kind": "inferred"})
        src = f.get("source_id")
        dst = f.get("destination_id")
        if src:
            _add_node(f"asset:{src}", src, "asset")
            edges.append({"source": f"asset:{src}", "target": fid, "label": "source_of", "relation_kind": "observed"})
        if dst:
            _add_node(f"asset:{dst}", dst, "asset")
            edges.append({"source": fid, "target": f"asset:{dst}", "label": "targets", "relation_kind": "observed"})
        for eid in (f.get("supporting_event_ids") or [])[:10]:
            if eid in events_by_id:
                _add_node(eid, eid, "evidence", timestamp=events_by_id[eid].timestamp)
                edges.append({"source": eid, "target": fid, "label": "supports", "relation_kind": "observed"})

    for ch in chains:
        cid = ch["chain_id"]
        _add_node(cid, f"chain:{ch.get('severity')}", "chain", stages=ch.get("stages"))
        edges.append({"source": investigation_id, "target": cid, "label": "reconstructs_chain", "relation_kind": "inferred"})
        for fid in ch.get("finding_ids", []):
            edges.append({"source": fid, "target": cid, "label": "belongs_to_chain", "relation_kind": "inferred"})

    for ar in agent_results:
        aid = f"agent:{ar['agent_id']}"
        _add_node(aid, ar["agent_id"], "agent", status=ar["status"], mode=ar.get("execution_mode"))
        edges.append({"source": aid, "target": investigation_id, "label": f"analyzed:{ar['status']}", "relation_kind": "inferred"})

    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "node_count": len(nodes),
        "edge_count": len(edges),
    }


def analyze_contradictions_and_false_positives(
    *,
    core_run: dict[str, Any],
) -> dict[str, Any]:
    """Surface explicit contradictions, missing context, and false-positive indicators."""
    findings = list(core_run.get("findings") or [])
    qa = dict(core_run.get("qa") or {})
    contradictions: list[dict[str, str]] = []
    fp_notes: list[dict[str, str]] = []

    if qa.get("rejected_count", 0) > 0:
        contradictions.append({
            "type": "qa_rejected_claim",
            "severity": "high",
            "detail": f"Content-checked QA rejected {qa['rejected_count']} claim(s) contradicting or lacking event evidence.",
        })

    for f in findings:
        lbl = str(f.get("label") or "")
        if lbl == "ssh_auth_failures_only":
            fp_notes.append({
                "type": "failures_without_success",
                "finding_id": f["finding_id"],
                "detail": "Repeated failed logins with zero accepted logins; no compromise claimed.",
            })
        elif lbl == "web_exploitation_indicators" and len(f.get("supporting_event_ids") or []) == 1:
            fp_notes.append({
                "type": "single_event_web_probe",
                "finding_id": f["finding_id"],
                "detail": "Single suspicious URI observation without corroborating follow-up activity; treat as indicator only.",
            })

    if core_run.get("injection_flagged_event_ids"):
        contradictions.append({
            "type": "prompt_injection_observed",
            "severity": "medium",
            "detail": f"{len(core_run['injection_flagged_event_ids'])} event(s) contained instruction-like text treated strictly as untrusted data.",
        })

    if core_run.get("password_spraying_status") == "unavailable_missing_account_token_hmac_key":
        fp_notes.append({
            "type": "spray_blind_spot",
            "finding_id": "n/a",
            "detail": "Password-spraying detection unavailable because no account_token HMAC key was configured during conversion.",
        })

    return {
        "contradiction_count": len(contradictions),
        "contradictions": contradictions,
        "false_positive_note_count": len(fp_notes),
        "false_positive_notes": fp_notes,
    }


def build_risk_explanation(
    *,
    core_run: dict[str, Any],
    contradiction_analysis: dict[str, Any],
) -> dict[str, Any]:
    """Produce explainable risk factors and uncertainty notes."""
    risk = dict(core_run.get("risk_assessment") or {})
    findings = list(core_run.get("findings") or [])
    chains = list(core_run.get("chains") or [])
    ev_refs = list(core_run.get("evidence_refs") or [])

    factors: list[str] = []
    if chains:
        factors.append(f"{len(chains)} correlated multi-stage attack chain(s) detected across event domains.")
    if any(f.get("compromise_suspected") for f in findings):
        factors.append("Observed failed authentication burst followed by accepted login from same source.")
    if any(f.get("stage") == "exfiltration" for f in findings):
        factors.append("Outbound byte volume exceeded configured synthetic threshold.")
    if contradiction_analysis["contradiction_count"] > 0:
        factors.append(f"{contradiction_analysis['contradiction_count']} contradiction/QA issue(s) reduced confidence.")
    if not factors:
        factors.append("No rule threshold exceeded across supplied offline events.")

    completeness = 1.0 if (ev_refs and contradiction_analysis["contradiction_count"] == 0) else (0.7 if ev_refs else 0.5)
    uncertainty: list[str] = [
        "Evaluated strictly on offline synthetic/exported records; not real-world accuracy.",
    ]
    if any(a.get("status") == "failed" for a in core_run.get("agent_results") or []):
        uncertainty.append("One or more specialist agents failed during analysis (partial result).")
    if contradiction_analysis["false_positive_note_count"] > 0:
        uncertainty.append("Contains false-positive/blind-spot notes requiring human analyst review.")

    return {
        "risk_tier": risk.get("risk_tier", "low"),
        "risk_score": risk.get("risk_score", 0),
        "confidence": risk.get("confidence", 0.0),
        "evidence_completeness": completeness,
        "risk_factors": factors,
        "uncertainty_notes": uncertainty,
    }


async def run_v05_investigation(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    events: list[NormalizedTrafficEvent],
    actor: str = "v05_engine",
    use_llm: bool = False,
    extra_claims: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the complete V0.5 investigation lifecycle and persist the report."""
    core_run = await run_unified_defence_core(
        db,
        tenant_id=tenant_id,
        events=events,
        actor=actor,
        use_llm=use_llm,
        extra_claims=extra_claims,
        persist=True,
    )
    report_id = f"rpt-v05-{uuid4().hex[:12]}"
    inv_id = str(core_run["investigation_id"])
    findings = list(core_run.get("findings") or [])
    chains = list(core_run.get("chains") or [])

    reconstruction = build_attack_chain_reconstruction(events, findings, chains)
    evidence_graph = build_evidence_intelligence_graph(
        investigation_id=inv_id,
        events=events,
        findings=findings,
        chains=chains,
        agent_results=list(core_run.get("agent_results") or []),
    )
    contradiction_analysis = analyze_contradictions_and_false_positives(core_run=core_run)
    risk_explanation = build_risk_explanation(core_run=core_run, contradiction_analysis=contradiction_analysis)

    report: dict[str, Any] = {
        "engine_version": V05_ENGINE_VERSION,
        "report_id": report_id,
        "investigation_id": inv_id,
        "core_run_id": core_run["run_id"],
        "event_count": core_run["event_count"],
        "evidence_refs": core_run["evidence_refs"],
        "agent_count": core_run["agent_count"],
        "agent_results": core_run["agent_results"],
        "agent_handoffs": core_run["agent_handoffs"],
        "attack_chain_reconstruction": reconstruction,
        "evidence_graph": evidence_graph,
        "contradiction_analysis": contradiction_analysis,
        "risk_explanation": risk_explanation,
        "qa": core_run["qa"],
        "proposals": core_run["proposals"],
        "approval": core_run["approval"],
        "explanation": core_run["explanation"],
        "created_at": _utc_iso(),
        "is_simulated": True,
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "can_self_approve": False,
    }

    db.add(
        GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=V05_REPORT_SCOPE,
            node_key=f"v05:{report_id}",
            node_type="v05_investigation_report",
            label=f"V0.5 Investigation ({risk_explanation['risk_tier']})",
            evidence_ids=list(core_run["evidence_refs"]),
            attributes=report,
        )
    )
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="v05_investigation.report_persisted",
        message=f"Persisted V0.5 investigation report {report_id} (risk={risk_explanation['risk_tier']}, chains={len(chains)})",
        payload={"report_id": report_id, "investigation_id": inv_id, "enforcement_executed": False},
    )
    await db.commit()
    return report


async def list_v05_reports(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == V05_REPORT_SCOPE,
            GraphNodeRow.node_type == "v05_investigation_report",
        )
        .order_by(GraphNodeRow.created_at.desc())
        .offset(max(0, offset))
        .limit(max(1, min(limit, 100)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [dict(r.attributes or {}) for r in rows]


async def get_v05_report(db: AsyncSession, *, tenant_id: UUID, report_id: str) -> dict[str, Any] | None:
    stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == V05_REPORT_SCOPE,
        GraphNodeRow.node_key == f"v05:{report_id}",
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    return dict(row.attributes or {}) if row is not None else None
