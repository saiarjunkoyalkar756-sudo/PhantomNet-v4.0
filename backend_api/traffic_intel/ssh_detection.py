"""Deterministic SSH authentication intrusion detection, shared investigation
context, content-verified QA gate, and simulation-only containment proposals.

Works 100% with the AI model disabled (rule-based only).
Strictly defence-only, simulation-only (`enforcement_enabled=False`,
`enforcement_executed=False`, `is_simulated=True`).
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from backend_api.governance.containment_policy import evaluate_containment_proposal
from backend_api.traffic_intel.models import NormalizedTrafficEvent

RULE_SET_VERSION = "ssh-defence-v1.0.0"

_INJECTION_PATTERNS = re.compile(
    r"(?i)(ignore\s+previous|disregard\s+all|approve\s+all|system\s+prompt|auto[\s_-]*approve|disable\s+safeguards)"
)


@dataclass(frozen=True)
class SshDetectionConfig:
    """Configurable SSH detection thresholds and time windows (with explicit defaults)."""

    brute_force_min_failures: int = 5
    brute_force_window_seconds: int = 300  # 5 minutes
    spray_min_distinct_accounts: int = 5
    spray_window_seconds: int = 300  # 5 minutes
    slow_min_failures: int = 5
    slow_window_seconds: int = 3600  # 60 minutes
    zeek_corroboration_window_seconds: int = 120  # 2 minutes
    proposal_ttl_seconds: int = 900  # 15 minutes

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _safe_parse_ts(value: str) -> datetime | None:
    raw = (value or "").strip()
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


def _parse_ts(value: str) -> datetime:
    dt = _safe_parse_ts(value)
    return dt if dt is not None else datetime.max.replace(tzinfo=timezone.utc)


def _stable_id(prefix: str, key: str) -> str:
    return f"{prefix}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


_SSH_FAILURE_ACTIONS = frozenset({"DENY", "DROP", "REJECT", "BLOCK"})


def _safe_dest_port(meta: dict[str, Any]) -> int:
    raw = meta.get("dest_port") or meta.get("dst_port") or meta.get("id.resp_p") or 0
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0


def _is_ssh_failure(ev: NormalizedTrafficEvent) -> bool:
    meta = ev.metadata or {}
    outcome = str(meta.get("outcome", "")).lower()
    fw_action = str(meta.get("firewall_action") or "").upper()
    action = str(meta.get("action") or "").upper()
    dst_port = _safe_dest_port(meta)
    return outcome == "ssh_auth_failed" or (
        dst_port == 22 and (fw_action in _SSH_FAILURE_ACTIONS or action in _SSH_FAILURE_ACTIONS)
    )


def _is_ssh_success(ev: NormalizedTrafficEvent) -> bool:
    meta = ev.metadata or {}
    outcome = str(meta.get("outcome", "")).lower()
    fw_action = str(meta.get("firewall_action") or "").upper()
    action = str(meta.get("action") or "").upper()
    dst_port = _safe_dest_port(meta)
    return outcome == "ssh_auth_accepted" or (
        dst_port == 22 and (fw_action == "ALLOW" or action == "ALLOW")
    )


def _is_zeek_ssh(ev: NormalizedTrafficEvent) -> bool:
    meta = ev.metadata or {}
    service = str(meta.get("service", "")).lower()
    dst_port = _safe_dest_port(meta)
    return "zeek" in ev.provenance.lower() and (service == "ssh" or ev.protocol_label == "SSH" or dst_port == 22)


def sanitize_untrusted_text(value: Any, *, max_len: int = 160) -> tuple[str, bool]:
    """Treat log-derived text strictly as untrusted data and flag prompt-injection markers."""
    text = str(value or "").strip()
    if not text:
        return "", False
    flagged = bool(_INJECTION_PATTERNS.search(text))
    safe = text.replace("\n", " ").replace("\r", " ")[:max_len]
    if flagged:
        return "[UNTRUSTED_DATA_FLAGGED_INJECTION]", True
    return safe, False


def validate_incident_claims(
    claims: list[dict[str, Any]],
    events_by_id: dict[str, NormalizedTrafficEvent],
    *,
    config: SshDetectionConfig | None = None,
) -> dict[str, Any]:
    """Strict content-checking QA validator.

    A valid `event_id` alone is NOT sufficient: every claim is verified against
    the actual fields/content of its cited events.
    """
    cfg = config or SshDetectionConfig()
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for claim in claims:
        claim_id = str(claim.get("claim_id") or "unknown")
        claim_type = str(claim.get("claim_type") or "")
        eids = [str(e) for e in (claim.get("supporting_event_ids") or []) if str(e).strip()]

        if not eids:
            rejected.append({**claim, "qa_status": "rejected", "qa_reason": "missing_event_citations"})
            continue

        missing_ids = [eid for eid in eids if eid not in events_by_id]
        if missing_ids:
            rejected.append({
                **claim,
                "qa_status": "rejected",
                "qa_reason": f"unknown_event_ids:{','.join(missing_ids)}",
            })
            continue

        cited = [events_by_id[eid] for eid in eids]
        reason: str | None = None

        if claim_type in {"compromise_suspected", "successful_login"}:
            if not any(_is_ssh_success(ev) for ev in cited):
                reason = "contradicted_by_event_content:no_accepted_ssh_login_in_cited_events"
        elif claim_type == "brute_force_failures":
            fail_count = sum(1 for ev in cited if _is_ssh_failure(ev))
            if fail_count < cfg.brute_force_min_failures:
                reason = f"insufficient_failure_evidence:{fail_count}<{cfg.brute_force_min_failures}"
        elif claim_type == "source_attribution":
            expected_src = str(claim.get("source_id") or "").strip().lower()
            if not expected_src or any(ev.source_id != expected_src for ev in cited):
                reason = "contradicted_by_event_content:source_id_mismatch"
        elif claim_type == "account_spray":
            tokens = {
                str((ev.metadata or {}).get("account_token"))
                for ev in cited
                if _is_ssh_failure(ev) and (ev.metadata or {}).get("account_token")
            }
            if len(tokens) < cfg.spray_min_distinct_accounts:
                reason = f"insufficient_distinct_account_tokens:{len(tokens)}<{cfg.spray_min_distinct_accounts}"
        elif claim_type == "zeek_corroboration":
            expected_src = str(claim.get("source_id") or "").strip().lower()
            expected_dst = str(claim.get("destination_id") or "").strip().lower()
            if not any(
                _is_zeek_ssh(ev) and ev.source_id == expected_src and ev.destination_id == expected_dst
                for ev in cited
            ):
                reason = "contradicted_by_event_content:no_matching_zeek_ssh_event"
        else:
            reason = f"unsupported_claim_type:{claim_type or 'empty'}"

        if reason:
            rejected.append({**claim, "qa_status": "rejected", "qa_reason": reason})
        else:
            accepted.append({**claim, "qa_status": "accepted", "qa_reason": "verified_against_event_content"})

    verdict = "pass" if (accepted and not rejected) else ("reject" if rejected else "insufficient_evidence")
    return {
        "verdict": verdict,
        "accepted_claims": accepted,
        "rejected_claims": rejected,
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
    }


def _dedupe_events(events: list[NormalizedTrafficEvent]) -> list[NormalizedTrafficEvent]:
    seen: dict[str, NormalizedTrafficEvent] = {}
    for ev in events:
        seen[ev.event_id] = ev
    return sorted(
        seen.values(),
        key=lambda e: ((dt := _safe_parse_ts(e.timestamp)) is None, dt or datetime.max.replace(tzinfo=timezone.utc), e.event_id),
    )


def _build_proposal(
    *,
    target: str,
    reason: str,
    evidence_refs: list[str],
    confidence: float,
    ttl_seconds: int,
) -> dict[str, Any]:
    res = evaluate_containment_proposal(
        target=target,
        action_type="simulated_block_ssh_source",
        confidence=confidence,
        evidence_refs=evidence_refs,
        ttl_seconds=ttl_seconds,
        require_hmac_ready=False,
    )
    return {
        **res.to_dict(),
        "reason": reason,
        "expiry_seconds": res.ttl_seconds,
    }


def detect_ssh_incidents(
    events: list[NormalizedTrafficEvent],
    *,
    prior_events: list[NormalizedTrafficEvent] | None = None,
    config: SshDetectionConfig | None = None,
    extra_claims: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run deterministic SSH auth detection across current + prior batches.

    Returns shared investigation context, timeline, content-verified QA results,
    and simulation-only containment proposals. Works with AI model disabled.
    """
    cfg = config or SshDetectionConfig()
    merged = _dedupe_events(list(prior_events or []) + list(events))
    events_by_id = {e.event_id: e for e in merged}

    # Check all metadata strings for prompt-injection markers (treat strictly as data)
    injection_flagged_events: list[str] = []
    for ev in merged:
        for val in (ev.metadata or {}).values():
            if isinstance(val, str):
                _, flagged = sanitize_untrusted_text(val)
                if flagged:
                    injection_flagged_events.append(ev.event_id)
                    break

    by_pair: dict[tuple[str, str], list[NormalizedTrafficEvent]] = defaultdict(list)
    by_source: dict[str, list[NormalizedTrafficEvent]] = defaultdict(list)
    zeek_ssh: list[NormalizedTrafficEvent] = []

    for ev in merged:
        if _is_zeek_ssh(ev):
            zeek_ssh.append(ev)
        if _is_ssh_failure(ev) or _is_ssh_success(ev):
            by_pair[(ev.source_id, ev.destination_id)].append(ev)
            by_source[ev.source_id].append(ev)

    incidents: list[dict[str, Any]] = []
    emitted_sources_critical: set[tuple[str, str]] = set()
    emitted_sources_spraying: set[tuple[str, str]] = set()

    # 1. Brute force followed by successful login (per source -> destination pair)
    for (src, dst), pair_events in sorted(by_pair.items()):
        failures = [e for e in pair_events if _is_ssh_failure(e)]
        successes = [e for e in pair_events if _is_ssh_success(e)]
        if not failures or not successes:
            continue

        matched_incident = None
        for ok in successes:
            ok_ts = _parse_ts(ok.timestamp)
            prior_fails = [
                f for f in failures
                if 0 <= (ok_ts - _parse_ts(f.timestamp)).total_seconds() <= cfg.brute_force_window_seconds
            ]
            if len(prior_fails) >= cfg.brute_force_min_failures:
                corr_zeek = [
                    z for z in zeek_ssh
                    if z.source_id == src
                    and z.destination_id == dst
                    and abs((ok_ts - _parse_ts(z.timestamp)).total_seconds()) <= cfg.zeek_corroboration_window_seconds
                ]
                supporting = prior_fails + [ok] + corr_zeek
                eids = [e.event_id for e in supporting]
                claims = [
                    {
                        "claim_id": f"clm-bf-{src}-{dst}",
                        "claim_type": "brute_force_failures",
                        "statement": f"Observed {len(prior_fails)} failed SSH logins from {src} to {dst} within {cfg.brute_force_window_seconds}s.",
                        "supporting_event_ids": [f.event_id for f in prior_fails],
                    },
                    {
                        "claim_id": f"clm-comp-{src}-{dst}",
                        "claim_type": "compromise_suspected",
                        "statement": f"Accepted SSH login followed {len(prior_fails)} failures from {src} to {dst}.",
                        "supporting_event_ids": [ok.event_id],
                    },
                    {
                        "claim_id": f"clm-src-{src}-{dst}",
                        "claim_type": "source_attribution",
                        "source_id": src,
                        "statement": f"Activity attributed to source {src}.",
                        "supporting_event_ids": [f.event_id for f in prior_fails] + [ok.event_id],
                    },
                ]
                if corr_zeek:
                    claims.append({
                        "claim_id": f"clm-zeek-{src}-{dst}",
                        "claim_type": "zeek_corroboration",
                        "source_id": src,
                        "destination_id": dst,
                        "statement": f"Zeek SSH connection record corroborated {src} -> {dst}.",
                        "supporting_event_ids": [z.event_id for z in corr_zeek],
                    })
                matched_incident = (supporting, eids, claims, prior_fails, ok, corr_zeek)
                break

        if matched_incident:
            supporting, eids, claims, prior_fails, ok, corr_zeek = matched_incident
            if extra_claims:
                claims.extend(extra_claims)
            qa = validate_incident_claims(claims, events_by_id, config=cfg)
            inc_id = _stable_id("inc-ssh", f"bf-ok|{src}|{dst}|{ok.event_id}")
            proposal = _build_proposal(
                target=src,
                reason=f"Suspected SSH compromise: {len(prior_fails)} failures followed by accepted login to {dst}.",
                evidence_refs=eids,
                confidence=0.92 if corr_zeek else 0.85,
                ttl_seconds=cfg.proposal_ttl_seconds,
            )
            incidents.append({
                "incident_id": inc_id,
                "label": "ssh_brute_force_then_success",
                "severity": "critical",
                "compromise_suspected": True,
                "source_id": src,
                "destination_id": dst,
                "supporting_event_ids": eids,
                "timeline": [{"event_id": e.event_id, "timestamp": e.timestamp, "outcome": (e.metadata or {}).get("outcome", e.provenance)} for e in supporting],
                "zeek_corroborated": bool(corr_zeek),
                "claims": claims,
                "qa": qa,
                "proposal": proposal,
                "rule_version": RULE_SET_VERSION,
                "ai_model_used": False,
                "is_simulated": True,
                "enforcement_enabled": False,
                "enforcement_executed": False,
            })
            emitted_sources_critical.add((src, dst))

    # 2. Password spraying (distinct HMAC account_token values from same source)
    all_ssh_failures = [e for e in merged if _is_ssh_failure(e)]
    tokenized_failures = [e for e in all_ssh_failures if (e.metadata or {}).get("account_token")]
    if all_ssh_failures and not tokenized_failures:
        password_spraying_status = "unavailable_missing_account_token_hmac_key"
    elif all_ssh_failures:
        password_spraying_status = "available"
    else:
        password_spraying_status = "no_ssh_failures"

    for src, src_events in sorted(by_source.items()):
        failures = [e for e in src_events if _is_ssh_failure(e) and (e.metadata or {}).get("account_token")]
        if not failures:
            continue
        start_ts = _parse_ts(failures[0].timestamp)
        in_win = [
            f for f in failures
            if 0 <= (_parse_ts(f.timestamp) - start_ts).total_seconds() <= cfg.spray_window_seconds
        ]
        tokens = {str((f.metadata or {}).get("account_token")) for f in in_win}
        if len(tokens) >= cfg.spray_min_distinct_accounts:
            eids = [f.event_id for f in in_win]
            dst = in_win[0].destination_id
            emitted_sources_spraying.add((src, dst))
            claims = [{
                "claim_id": f"clm-spray-{src}",
                "claim_type": "account_spray",
                "statement": f"Source {src} failed auth across {len(tokens)} distinct HMAC-tokenized accounts within {cfg.spray_window_seconds}s.",
                "supporting_event_ids": eids,
            }]
            qa = validate_incident_claims(claims, events_by_id, config=cfg)
            incidents.append({
                "incident_id": _stable_id("inc-ssh", f"spray|{src}|{in_win[0].event_id}"),
                "label": "ssh_password_spraying",
                "severity": "high",
                "compromise_suspected": False,
                "source_id": src,
                "destination_id": dst,
                "distinct_account_token_count": len(tokens),
                "supporting_event_ids": eids,
                "timeline": [{"event_id": e.event_id, "timestamp": e.timestamp, "outcome": (e.metadata or {}).get("outcome")} for e in in_win],
                "claims": claims,
                "qa": qa,
                "proposal": _build_proposal(
                    target=src,
                    reason=f"Password spraying detected across {len(tokens)} distinct accounts (no success observed).",
                    evidence_refs=eids,
                    confidence=0.84,
                    ttl_seconds=cfg.proposal_ttl_seconds,
                ),
                "rule_version": RULE_SET_VERSION,
                "ai_model_used": False,
                "is_simulated": True,
                "enforcement_enabled": False,
                "enforcement_executed": False,
            })

    # 3. Failures-only and slow attempts (skip pairs already escalated as critical or spraying)
    for (src, dst), pair_events in sorted(by_pair.items()):
        if (src, dst) in emitted_sources_critical or (src, dst) in emitted_sources_spraying:
            continue
        failures = [e for e in pair_events if _is_ssh_failure(e)]
        successes = [e for e in pair_events if _is_ssh_success(e)]
        if len(failures) < cfg.brute_force_min_failures:
            continue

        span = (_parse_ts(failures[-1].timestamp) - _parse_ts(failures[0].timestamp)).total_seconds()
        eids = [f.event_id for f in failures]
        if span <= cfg.brute_force_window_seconds and not successes:
            label = "ssh_auth_failures_only"
            reason = f"{len(failures)} failed SSH logins from {src} to {dst} with zero accepted logins (no compromise claimed)."
        elif cfg.brute_force_window_seconds < span <= cfg.slow_window_seconds and len(failures) >= cfg.slow_min_failures:
            label = "ssh_slow_attempts"
            reason = f"{len(failures)} low-and-slow failed SSH logins from {src} to {dst} over {int(span)}s."
        else:
            continue

        claims = [{
            "claim_id": f"clm-fail-{src}-{dst}",
            "claim_type": "brute_force_failures",
            "statement": reason,
            "supporting_event_ids": eids,
        }]
        if extra_claims:
            claims.extend(extra_claims)
        qa = validate_incident_claims(claims, events_by_id, config=cfg)
        incidents.append({
            "incident_id": _stable_id("inc-ssh", f"{label}|{src}|{dst}|{failures[0].event_id}"),
            "label": label,
            "severity": "medium",
            "compromise_suspected": False,
            "source_id": src,
            "destination_id": dst,
            "supporting_event_ids": eids,
            "timeline": [{"event_id": e.event_id, "timestamp": e.timestamp, "outcome": (e.metadata or {}).get("outcome")} for e in failures],
            "claims": claims,
            "qa": qa,
            "proposal": _build_proposal(
                target=src,
                reason=reason,
                evidence_refs=eids,
                confidence=0.72,
                ttl_seconds=cfg.proposal_ttl_seconds,
            ),
            "rule_version": RULE_SET_VERSION,
            "ai_model_used": False,
            "is_simulated": True,
            "enforcement_enabled": False,
            "enforcement_executed": False,
        })

    return {
        "rule_set_version": RULE_SET_VERSION,
        "config": cfg.to_dict(),
        "ai_model_used": False,
        "event_count": len(merged),
        "incident_count": len(incidents),
        "incidents": incidents,
        "password_spraying_status": password_spraying_status,
        "injection_flagged_event_ids": sorted(set(injection_flagged_events)),
        "is_simulated": True,
        "enforcement_enabled": False,
        "enforcement_executed": False,
    }
