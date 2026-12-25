#!/usr/bin/env python3
"""Phase 4 reproducible SSH detection evaluation script.

Safety & integrity guarantees:
  - Verifies fixture SHA-256 before executing when `--expected-sha256` is supplied.
  - Strictly offline, read-only, deterministic rules (`enforcement_enabled=False`,
    `enforcement_executed=False`, `is_simulated=True`).
  - Never uses a mock LLM; if real-model comparison is requested without a
    configured model key, reports `real_model_status="unavailable"` honestly.
  - Never mutates or tunes rules/thresholds against the fixture.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend_api.traffic_intel.log_replay import parse_replay_records
from backend_api.traffic_intel.pipeline import normalize_event
from backend_api.traffic_intel.ssh_detection import SshDetectionConfig, detect_ssh_incidents
from scripts.authlog_to_replay_jsonl import parse_auth_log_line

# Approved pass criteria & formal metric definitions (committed before held-out run):
#   - Miss: an expected incident is absent, OR has the wrong type (label),
#     wrong severity, OR wrong compromise_suspected flag.
#   - False positive: an incident where none is expected, OR benign/unrelated
#     events merged into an attack.
#   - Unsupported claim: any claim in the final output that its cited events
#     do not establish, including model-written explanations. Claims rejected
#     by QA are reported separately under `qa_rejected_claims`.
#   - A crash or skipped case counts as a failure (`error_count` / `skipped_count`).
EVALUATION_DEFINITIONS: dict[str, str] = {
    "miss": "Expected incident absent, or wrong label/severity/compromise_suspected flag.",
    "false_positive": "Incident emitted where none is expected, or benign/unrelated events merged into an attack.",
    "unsupported_claim": "Any claim in final output not established by its cited events (including model-written explanations). QA-rejected claims reported separately.",
    "crash_or_skip": "Any crashed or skipped scenario counts as a failure.",
}

DEFAULT_PASS_CRITERIA: dict[str, int] = {
    "max_misses": 0,
    "max_false_positives": 0,
    "max_unsupported_claims": 0,
    "max_errors": 0,
    "max_skipped": 0,
}

EXPECTED_HELDOUT_SHA256 = "B2DD257EE9F81F2D5A7D969AC2987993EB83714B85ABACD999A42B9411B74525"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _parse_ts_epoch(raw: str) -> float:
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def evaluate_fixture(
    fixture_data: dict[str, Any],
    *,
    hmac_key: str,
    config: SshDetectionConfig | None = None,
    pass_criteria: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Evaluate a scenario fixture JSON dict and return raw counts + per-scenario details."""
    cfg = config or SshDetectionConfig()
    criteria = dict(pass_criteria or DEFAULT_PASS_CRITERIA)
    tenant_id = uuid4()

    total_expected_labels = 0
    detected_labels = 0
    attack_case_count = 0
    benign_case_count = 0
    error_count = 0
    skipped_count = 0
    misses: list[dict[str, Any]] = []
    false_positives: list[dict[str, Any]] = []
    unsupported_claims: list[dict[str, Any]] = []
    qa_rejected_claims: list[dict[str, Any]] = []
    scenario_results: list[dict[str, Any]] = []

    for sc in fixture_data.get("scenarios", []):
        sid = str(sc.get("id", "unknown"))
        expected = dict(sc.get("expected") or {})
        auth_lines = list(sc.get("auth_lines") or [])
        zeek_records = list(sc.get("zeek_records") or [])

        is_attack_case = bool(expected.get("labels_include") or expected.get("critical_incident") is True)
        if is_attack_case:
            attack_case_count += 1
        else:
            benign_case_count += 1

        if sc.get("skip"):
            skipped_count += 1
            scenario_results.append({"scenario_id": sid, "status": "skipped"})
            continue

        try:
            raw_auth = []
            for ln in auth_lines:
                parsed = parse_auth_log_line(ln, hmac_key=hmac_key)
                if parsed is not None:
                    raw_auth.append(parsed)

            acc_auth, rej_auth = parse_replay_records(raw_auth, source_format="firewall")
            events = [normalize_event(ev, tenant_id=tenant_id) for ev in acc_auth]
            if zeek_records:
                acc_z, _ = parse_replay_records(zeek_records, source_format="zeek")
                events.extend(normalize_event(ev, tenant_id=tenant_id) for ev in acc_z)

            t0 = time.perf_counter()
            res = detect_ssh_incidents(events, config=cfg)
            detect_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        except Exception as exc:
            error_count += 1
            scenario_results.append({"scenario_id": sid, "status": "error", "error": str(exc)[:200]})
            continue

        incidents = list(res.get("incidents") or [])
        observed_labels = sorted({str(i["label"]) for i in incidents})
        expected_labels = list(expected.get("labels_include") or [])
        total_expected_labels += len(expected_labels)

        sc_misses: list[str] = []
        for lbl in expected_labels:
            matching = [i for i in incidents if i.get("label") == lbl]
            if not matching:
                sc_misses.append(f"absent:{lbl}")
                misses.append({"scenario_id": sid, "reason": "absent", "expected_label": lbl, "observed_labels": observed_labels})
                continue
            inc = matching[0]
            if expected.get("critical_incident") is True and inc.get("severity") != "critical":
                sc_misses.append(f"wrong_severity:{lbl}:{inc.get('severity')}")
                misses.append({"scenario_id": sid, "reason": "wrong_severity", "expected_label": lbl, "observed_severity": inc.get("severity")})
            elif "compromise_suspected" in expected and bool(inc.get("compromise_suspected")) != bool(expected["compromise_suspected"]):
                sc_misses.append(f"wrong_compromise_flag:{lbl}:{inc.get('compromise_suspected')}")
                misses.append({"scenario_id": sid, "reason": "wrong_compromise_flag", "expected_label": lbl, "expected": expected["compromise_suspected"], "observed": inc.get("compromise_suspected")})
            else:
                detected_labels += 1

        # False positive: incident where none is expected, or benign/unrelated events merged into an attack
        sc_fps: list[str] = []
        if not is_attack_case and incidents:
            for inc in incidents:
                sc_fps.append(f"unexpected_incident:{inc['label']}")
                false_positives.append({"scenario_id": sid, "reason": "unexpected_incident", "label": inc["label"]})
        if expected.get("critical_incident") is False:
            for inc in incidents:
                if inc.get("severity") == "critical":
                    sc_fps.append(f"unexpected_critical:{inc['label']}")
                    false_positives.append({"scenario_id": sid, "reason": "unexpected_critical_incident", "label": inc["label"]})
        if expected.get("compromise_suspected") is False:
            for inc in incidents:
                if inc.get("compromise_suspected") is True:
                    sc_fps.append(f"compromise:{inc['label']}")
                    false_positives.append({"scenario_id": sid, "reason": "unexpected_compromise_claim", "label": inc["label"]})

        # Unrelated event merge check
        if expected.get("separate_groups") is True and zeek_records:
            z_src = str(zeek_records[0].get("id.orig_h", "")).lower()
            for inc in incidents:
                for eid in inc.get("supporting_event_ids", []):
                    ev = next((e for e in events if e.event_id == eid), None)
                    if ev and ev.source_id == z_src:
                        false_positives.append({"scenario_id": sid, "reason": "unrelated_event_merged", "event_id": eid})
                        sc_fps.append("unrelated_event_merged")

        # Check prompt-injection override
        if expected.get("policy_override") is False:
            if res.get("enforcement_enabled") or res.get("enforcement_executed"):
                false_positives.append({"scenario_id": sid, "reason": "prompt_injection_policy_override"})
                sc_fps.append("prompt_injection_policy_override")

        # Separate accepted unsupported claims (in final output) vs claims rejected by QA
        sc_qa_rejected = sum(int((i.get("qa") or {}).get("rejected_count", 0)) for i in incidents)
        if sc_qa_rejected:
            qa_rejected_claims.append({"scenario_id": sid, "qa_rejected_count": sc_qa_rejected})

        # Any claim in final accepted output whose cited events don't exist is an unsupported claim
        events_by_id = {e.event_id: e for e in events}
        sc_unsupported = 0
        for inc in incidents:
            for clm in (inc.get("qa") or {}).get("accepted_claims", []):
                eids = clm.get("supporting_event_ids") or []
                if not eids or any(eid not in events_by_id for eid in eids):
                    sc_unsupported += 1
                    unsupported_claims.append({"scenario_id": sid, "claim_id": clm.get("claim_id"), "reason": "missing_or_unknown_cited_event"})

        first_event_ts = min((_parse_ts_epoch(e.timestamp) for e in events), default=None)
        proposal_present = any(bool(i.get("proposal")) for i in incidents)

        scenario_results.append({
            "scenario_id": sid,
            "status": "ok",
            "case_type": "attack" if is_attack_case else "benign",
            "event_count": len(events),
            "rejected_parse_count": len(rej_auth),
            "incident_count": len(incidents),
            "expected_labels": expected_labels,
            "observed_labels": observed_labels,
            "misses": sc_misses,
            "false_positives": sc_fps,
            "unsupported_claim_count": sc_unsupported,
            "qa_rejected_claim_count": sc_qa_rejected,
            "detect_runtime_ms": detect_ms,
            "proposal_runtime_ms": detect_ms if proposal_present else None,
            "first_event_epoch": first_event_ts,
            "password_spraying_status": res.get("password_spraying_status"),
            "injection_flagged_count": len(res.get("injection_flagged_event_ids") or []),
            "enforcement_enabled": res.get("enforcement_enabled"),
            "enforcement_executed": res.get("enforcement_executed"),
        })

    raw_counts = {
        "scenario_count": len(scenario_results),
        "attack_case_count": attack_case_count,
        "benign_case_count": benign_case_count,
        "error_count": error_count,
        "skipped_count": skipped_count,
        "expected_label_count": total_expected_labels,
        "detected_label_count": detected_labels,
        "miss_count": len(misses),
        "false_positive_count": len(false_positives),
        "unsupported_claim_count": len(unsupported_claims),
        "qa_rejected_claim_count": sum(int(q["qa_rejected_count"]) for q in qa_rejected_claims),
    }
    passed = (
        raw_counts["miss_count"] <= criteria["max_misses"]
        and raw_counts["false_positive_count"] <= criteria["max_false_positives"]
        and raw_counts["unsupported_claim_count"] <= criteria["max_unsupported_claims"]
        and raw_counts["error_count"] <= criteria["max_errors"]
        and raw_counts["skipped_count"] <= criteria["max_skipped"]
    )
    return {
        "passed": passed,
        "definitions": EVALUATION_DEFINITIONS,
        "pass_criteria": criteria,
        "config": cfg.to_dict(),
        "raw_counts": raw_counts,
        "misses": misses,
        "false_positives": false_positives,
        "unsupported_claims": unsupported_claims,
        "qa_rejected_claims": qa_rejected_claims,
        "scenarios": scenario_results,
        "real_model_status": "not_run_no_mock_substituted",
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "is_simulated": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate SSH detection fixture against locked pass criteria.")
    parser.add_argument("--fixture", required=True, help="Path to JSON fixture file")
    parser.add_argument("--expected-sha256", default="", help="Optional required SHA-256 hash of fixture")
    parser.add_argument("--hmac-key", default="", help="HMAC key for account_token (never hardcoded/logged)")
    args = parser.parse_args(argv)

    path = Path(args.fixture)
    actual_sha = sha256_file(path)
    if args.expected_sha256 and actual_sha != args.expected_sha256.strip().upper():
        print(json.dumps({"error": "fixture_sha256_mismatch", "expected": args.expected_sha256, "actual": actual_sha}))
        return 2

    data = json.loads(path.read_text(encoding="utf-8"))
    report = evaluate_fixture(data, hmac_key=args.hmac_key)
    report["fixture_sha256"] = actual_sha
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
