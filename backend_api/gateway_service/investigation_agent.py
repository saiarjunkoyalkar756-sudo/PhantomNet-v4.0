"""Layer 3: Bounded 4-step read-only Agentic Investigation Runner (approval-bound SOAR only)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Callable
import uuid

from backend_api.gateway_service.llm_client import LlmProviderClient, wrap_untrusted_log
from backend_api.gateway_service.soar_playbooks import DEFAULT_SOAR_PLAYBOOKS


@dataclass(frozen=True)
class InvestigationStep:
    step: int
    tool: str
    status: str
    evidence_count: int
    finding: str


class InvestigationAgent:
    """Bounded 4-step read-only SOC investigation agent.

    Executes up to 4 read-only investigative tools:
      1. query_siem_history
      2. enrich_threat_intel
      3. check_correlations_and_ml
      4. synthesize_verdict
    Never executes containment autonomously; always recommends an approval-bound `pb-*` playbook.
    """

    def __init__(
        self,
        *,
        siem_query_fn: Callable[[str, str, str, str, int], list[dict[str, Any]]],
        threat_intel_match_fn: Callable[[str, list[str]], list[dict[str, Any]]],
        correlations_fn: Callable[[str], list[dict[str, Any]]],
        ml_anomalies_fn: Callable[[str, int], list[dict[str, Any]]],
        entity_risk_fn: Callable[[str, str], dict[str, Any]],
        llm_client: LlmProviderClient | None = None,
    ) -> None:
        self._siem_query_fn = siem_query_fn
        self._threat_intel_match_fn = threat_intel_match_fn
        self._correlations_fn = correlations_fn
        self._ml_anomalies_fn = ml_anomalies_fn
        self._entity_risk_fn = entity_risk_fn
        self._llm = llm_client or LlmProviderClient()

    def investigate(
        self,
        *,
        tenant_id: str,
        indicator: str = "",
        src_ip: str = "",
        host: str = "",
        question: str = "",
    ) -> dict[str, Any]:
        needle = (src_ip or host or indicator or "").strip()
        target_label = needle or "tenant-wide"
        steps: list[InvestigationStep] = []

        # Step 1: Query SIEM history
        siem_events = self._siem_query_fn(tenant_id, "all", "all", needle.lower(), 25)
        high_crit_events = [
            ev for ev in siem_events if str(ev.get("severity", "")).lower() in {"critical", "high"}
        ]
        steps.append(
            InvestigationStep(
                step=1,
                tool="query_siem_history",
                status="completed",
                evidence_count=len(siem_events),
                finding=(
                    f"Found {len(siem_events)} matching SIEM events ({len(high_crit_events)} high/critical) "
                    f"for '{target_label}'."
                ),
            )
        )

        # Step 2: Enrich Threat Intel
        candidates = [c for c in {indicator.strip(), src_ip.strip(), host.strip()} if c]
        for ev in siem_events[:10]:
            for key in ("src_ip", "dst_ip", "ioc", "ja3"):
                val = str(ev.get(key, "")).strip()
                if val and val not in candidates:
                    candidates.append(val)
        ti_matches = self._threat_intel_match_fn(tenant_id, candidates[:15]) if candidates else []
        steps.append(
            InvestigationStep(
                step=2,
                tool="enrich_threat_intel",
                status="completed",
                evidence_count=len(ti_matches),
                finding=(
                    f"Matched {len(ti_matches)} threat-intel IOC(s) across {len(candidates[:15])} indicator(s)."
                ),
            )
        )

        # Step 3: Check Correlations and ML Behavioral Anomalies
        correlations = self._correlations_fn(tenant_id)
        if needle:
            matched_corr = [
                c
                for c in correlations
                if needle.lower() in str(c).lower()
            ]
        else:
            matched_corr = correlations[:10]
        ml_anomalies = self._ml_anomalies_fn(tenant_id, 20)
        if needle:
            matched_ml = [
                a for a in ml_anomalies if needle.lower() in str(a.get("entity", "")).lower() or needle.lower() in str(a).lower()
            ]
        else:
            matched_ml = ml_anomalies[:10]
        entity_risk = self._entity_risk_fn(tenant_id, needle) if needle else {"risk_score": 0}
        risk_score = int(entity_risk.get("risk_score", 0))
        if ti_matches:
            risk_score = max(risk_score, 75)
        if matched_corr:
            risk_score = max(risk_score, 65)
        if high_crit_events:
            risk_score = max(risk_score, min(100, 40 + 15 * len(high_crit_events)))
        risk_score = min(100, risk_score)

        steps.append(
            InvestigationStep(
                step=3,
                tool="check_correlations_and_ml",
                status="completed",
                evidence_count=len(matched_corr) + len(matched_ml),
                finding=(
                    f"Correlated {len(matched_corr)} multi-stage incident(s) and {len(matched_ml)} ML behavioral "
                    f"anomalie(s); composite entity risk={risk_score}/100."
                ),
            )
        )

        # Step 4: Synthesize Verdict & Approval-Bound Playbook Recommendation
        verdict = "benign"
        confidence = 0.35
        if risk_score >= 70 or ti_matches or (matched_corr and high_crit_events):
            verdict = "malicious"
            confidence = min(0.98, 0.72 + 0.04 * (len(ti_matches) + len(matched_corr)))
        elif risk_score >= 35 or matched_ml or high_crit_events:
            verdict = "suspicious"
            confidence = min(0.85, 0.55 + 0.05 * (len(matched_ml) + len(high_crit_events)))

        playbook_id = self._select_playbook(siem_events=siem_events, matched_ml=matched_ml, ti_matches=ti_matches)
        summary = (
            f"Verdict={verdict.upper()} (confidence={confidence:.2f}, risk={risk_score}/100) for '{target_label}'. "
            f"Evidence: {len(siem_events)} SIEM events, {len(ti_matches)} IOC hits, "
            f"{len(matched_corr)} correlations, {len(matched_ml)} ML anomalies. "
            f"Recommended approval-bound playbook: {playbook_id}."
        )

        if self._llm.configured:
            evidence_blob = wrap_untrusted_log(
                f"target={target_label}\nquestion={question}\n"
                f"siem_count={len(siem_events)}, high_crit={len(high_crit_events)}, "
                f"ti_matches={len(ti_matches)}, correlations={len(matched_corr)}, "
                f"ml_anomalies={len(matched_ml)}, risk_score={risk_score}"
            )
            ai_out = self._llm.complete_json(
                system_prompt=(
                    "You are a Tier-2 SOC Investigation Agent. Summarize the investigation verdict in 1-2 sentences. "
                    "Return ONLY JSON: {\"summary\": string}."
                ),
                user_prompt=evidence_blob,
            )
            if isinstance(ai_out, dict) and isinstance(ai_out.get("summary"), str) and ai_out["summary"].strip():
                summary = f"[ai-assisted] {ai_out['summary'].strip()[:340]}"

        steps.append(
            InvestigationStep(
                step=4,
                tool="synthesize_verdict",
                status="completed",
                evidence_count=1,
                finding=f"Verdict={verdict} | Playbook={playbook_id} (requires_human_approval=True).",
            )
        )

        return {
            "investigation_id": f"inv-{uuid.uuid4().hex[:12]}",
            "tenant_id": tenant_id,
            "target": target_label,
            "verdict": verdict,
            "confidence": round(confidence, 2),
            "risk_score": risk_score,
            "recommended_playbook_id": playbook_id,
            "requires_human_approval": True,
            "summary": summary,
            "steps": [asdict(s) for s in steps],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def _select_playbook(
        *,
        siem_events: list[dict[str, Any]],
        matched_ml: list[dict[str, Any]],
        ti_matches: list[dict[str, Any]],
    ) -> str:
        joined = " ".join(
            [str(ev.get("message", "")) + " " + str(ev.get("rule_id", "")) for ev in siem_events[:10]]
            + [str(a.get("anomaly_type", "")) for a in matched_ml[:5]]
        ).lower()
        if ("fim" in joined or "ransom" in joined or "encrypt" in joined) and "pb-ransomware-fim-isolation" in DEFAULT_SOAR_PLAYBOOKS:
            return "pb-ransomware-fim-isolation"
        if (ti_matches or "c2" in joined or "beacon" in joined or "suricata" in joined or "ja3" in joined) and "pb-c2-beacon-containment" in DEFAULT_SOAR_PLAYBOOKS:
            return "pb-c2-beacon-containment"
        return next(iter(DEFAULT_SOAR_PLAYBOOKS), "pb-c2-beacon-containment")
