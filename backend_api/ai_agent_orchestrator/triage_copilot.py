"""Optional AI Triage Copilot for PhantomNet-v4.0.

Works 100% deterministically when PHANTOMNET_AI_ENABLED=false (default-safe),
and enriches triage summaries when optional AI mode is enabled.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

PLAYBOOK_BY_MITRE: dict[str, tuple[str, tuple[str, ...]]] = {
    "T1071.001": (
        "block_indicator",
        (
            "Verify C2 destination IP/domain in Threat Intelligence",
            "Inspect outbound TLS JA3/SNI and process tree on source host",
            "Create TTL-bounded block_indicator containment request",
        ),
    ),
    "T1071.004": (
        "block_indicator",
        (
            "Inspect recursive DNS logs for high-entropy TXT/NULL queries",
            "Isolate source endpoint if active exfiltration is confirmed",
        ),
    ),
    "T1098": (
        "revoke_credentials",
        (
            "Audit recent IAM policy attachments in CloudTrail",
            "Revoke newly issued access keys or temporary STS sessions",
        ),
    ),
    "T1078": (
        "isolate_endpoint",
        (
            "Verify Kubernetes audit trail for anonymous or unexpected token usage",
            "Rotate cluster credentials and enforce RBAC least privilege",
        ),
    ),
    "T1110": (
        "block_indicator",
        (
            "Correlate failed login bursts across gateway and SSH telemetry",
            "Apply temporary IP block with TTL expiry",
        ),
    ),
}


@dataclass(frozen=True)
class TriageRecommendation:
    """Structured triage recommendation returned by the copilot."""

    tenant_id: str
    ai_enabled: bool
    priority: str
    recommended_action: str
    mitre_technique: str
    summary: str
    next_steps: tuple[str, ...]


class TriageCopilot:
    """Deterministic-first alert triage copilot with optional AI enrichment toggle."""

    def __init__(self, *, ai_enabled: bool | None = None) -> None:
        if ai_enabled is None:
            ai_enabled = os.getenv("PHANTOMNET_AI_ENABLED", "false").lower() == "true"
        self.ai_enabled = ai_enabled

    def triage(
        self,
        *,
        tenant_id: str,
        title: str,
        severity: str,
        mitre_technique: str = "T1071.001",
        src_ip: str | None = None,
    ) -> TriageRecommendation:
        from backend_api.gateway_service.llm_client import LlmProviderClient, wrap_untrusted_log

        sev = severity.lower()
        priority = "P1" if sev == "critical" else "P2" if sev == "high" else "P3" if sev == "medium" else "P4"
        action, steps = PLAYBOOK_BY_MITRE.get(
            mitre_technique,
            (
                "investigate",
                (
                    "Collect correlated SIEM, network, and endpoint evidence",
                    "Escalate to SOC analyst if malicious intent is confirmed",
                ),
            ),
        )
        mode_label = "ai-assisted" if self.ai_enabled else "deterministic"
        target_note = f" from {src_ip}" if src_ip else ""
        summary = f"[{mode_label}] {priority} triage for '{title}'{target_note} ({mitre_technique}): recommend {action}."

        if self.ai_enabled:
            llm = getattr(self, "_llm_client", None) or LlmProviderClient()
            if llm.configured:
                telemetry_block = wrap_untrusted_log(
                    f"title={title}\nseverity={sev}\nmitre_technique={mitre_technique}\nsrc_ip={src_ip or 'unknown'}"
                )
                ai_out = llm.complete_json(
                    system_prompt=(
                        "You are a SOC triage copilot. Return ONLY JSON with keys: "
                        "summary (string), recommended_action (string), priority (P1|P2|P3|P4), next_steps (array of 2-4 strings)."
                    ),
                    user_prompt=f"Triage this alert:\n{telemetry_block}",
                )
                if isinstance(ai_out, dict):
                    ai_prio = str(ai_out.get("priority", "")).upper()
                    if ai_prio in {"P1", "P2", "P3", "P4"}:
                        # Enforce deterministic severity floors so LLM cannot downgrade critical/high alerts
                        if sev == "critical":
                            priority = "P1"
                        elif sev == "high" and ai_prio in {"P3", "P4"}:
                            priority = "P2"
                        else:
                            priority = ai_prio
                    if isinstance(ai_out.get("recommended_action"), str) and ai_out["recommended_action"].strip():
                        action = ai_out["recommended_action"].strip()[:64]
                    if isinstance(ai_out.get("summary"), str) and ai_out["summary"].strip():
                        summary = f"[ai-assisted] {ai_out['summary'].strip()[:320]}"
                    if isinstance(ai_out.get("next_steps"), list):
                        cleaned_steps = tuple(
                            str(item).strip()[:160] for item in ai_out["next_steps"][:4] if str(item).strip()
                        )
                        if cleaned_steps:
                            steps = cleaned_steps

        return TriageRecommendation(
            tenant_id=tenant_id,
            ai_enabled=self.ai_enabled,
            priority=priority,
            recommended_action=action,
            mitre_technique=mitre_technique,
            summary=summary,
            next_steps=steps,
        )

    def translate_nl_to_siem_query(self, question: str) -> dict[str, str]:
        """Translate a natural-language SOC question into SIEM filter parameters."""
        llm = getattr(self, "_llm_client", None)
        return translate_nl_to_siem_query(question, llm_client=llm)


def translate_nl_to_siem_query(question: str, llm_client: object | None = None) -> dict[str, str]:
    """Translate a natural-language SOC question into SIEM filters with deterministic fallback."""
    import re
    from backend_api.gateway_service.llm_client import LlmProviderClient, scrub_sensitive_text

    cleaned_q = scrub_sensitive_text((question or "").strip())[:500]
    client = llm_client if isinstance(llm_client, LlmProviderClient) else LlmProviderClient()

    if client.configured and cleaned_q:
        ai_out = client.complete_json(
            system_prompt=(
                "Convert the SOC analyst question into SIEM query filters. Return ONLY JSON with keys: "
                "severity (''|critical|high|medium|low|info), format (''|cef|leef|syslog|json|wazuh|suricata), "
                "search (short keyword/IP/MITRE filter string), explanation (1 sentence)."
            ),
            user_prompt=cleaned_q,
        )
        if isinstance(ai_out, dict):
            sev = str(ai_out.get("severity", "")).strip().lower()
            fmt = str(ai_out.get("format", "")).strip().lower()
            if sev not in {"", "critical", "high", "medium", "low", "info"}:
                sev = ""
            if fmt not in {"", "cef", "leef", "syslog", "json", "wazuh", "suricata"}:
                fmt = ""
            search = str(ai_out.get("search", "")).strip()[:120]
            explanation = str(ai_out.get("explanation", "")).strip()[:240] or "AI-translated SIEM filter."
            return {
                "severity": sev,
                "format": fmt,
                "search": search,
                "explanation": explanation,
                "mode": "llm",
            }

    q = cleaned_q.lower()
    sev = ""
    if "critical" in q or "p1" in q:
        sev = "critical"
    elif "high" in q or "p2" in q:
        sev = "high"
    elif "medium" in q or "p3" in q:
        sev = "medium"
    elif "low" in q or "p4" in q:
        sev = "low"

    fmt = ""
    for candidate in ("wazuh", "suricata", "cef", "leef", "syslog", "json"):
        if candidate in q:
            fmt = candidate
            break

    search = ""
    ip_match = re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", cleaned_q)
    mitre_match = re.search(r"\bT\d{4}(?:\.\d{3})?\b", cleaned_q, re.IGNORECASE)
    if ip_match:
        search = ip_match.group(0)
    elif mitre_match:
        search = mitre_match.group(0).upper()
    else:
        keywords = (
            "powershell", "mimikatz", "lsass", "ssh", "brute", "dns", "sudo",
            "ransomware", "beacon", "c2", "lateral", "exfil", "failed", "login",
            "root", "admin", "curl", "wget", "sql", "xss", "scanner",
        )
        matched = [kw for kw in keywords if kw in q]
        if matched:
            search = matched[0]

    parts = []
    if sev:
        parts.append(f"severity={sev}")
    if fmt:
        parts.append(f"format={fmt}")
    if search:
        parts.append(f"search='{search}'")
    explanation = f"Deterministic filter ({', '.join(parts)})" if parts else "Showing all recent SIEM events."
    return {
        "severity": sev,
        "format": fmt,
        "search": search,
        "explanation": explanation,
        "mode": "deterministic",
    }
