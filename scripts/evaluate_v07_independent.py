"""Reproducible offline V0.7 independent evaluation runner.

Evaluates `run_v06_decision_quality` (with V0.7 trust/explainability hardening)
against `tests/fixtures/v07_independent_eval_set.json`.

Strictly offline & synthetic: zero live traffic, zero live adapters, zero LLMs.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend_api.runtime.v06_decision_quality import run_v06_decision_quality  # noqa: E402
from backend_api.shared.database import Base  # noqa: E402
from backend_api.traffic_intel.models import NormalizedTrafficEvent  # noqa: E402

FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "v07_independent_eval_set.json"


async def evaluate_all() -> dict:
    raw = FIXTURE_PATH.read_bytes()
    fixture_sha256 = hashlib.sha256(raw).hexdigest().upper()
    dataset = json.loads(raw.decode("utf-8"))

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    tp = fp = tn = fn = 0
    results = []

    try:
        for sc in dataset["scenarios"]:
            tid = uuid4()
            events = [
                NormalizedTrafficEvent(
                    event_id=e["event_id"],
                    tenant_id=tid,
                    timestamp=e["ts"],
                    source_id=e["src"],
                    destination_id=e["dst"],
                    protocol_label=e["proto"],
                    event_category="connection",
                    direction="inbound",
                    metadata=dict(e.get("meta") or {}),
                    is_synthetic=True,
                    provenance=e["prov"],
                    scenario=sc["id"],
                )
                for e in sc["events"]
            ]

            async def _run_once():
                async with sessions() as db:
                    if sc.get("fail_dns_agent"):
                        with patch("backend_api.runtime.defence_core.analyze_dns_metadata", side_effect=RuntimeError("eval_dns_fail")):
                            return await run_v06_decision_quality(
                                db, tenant_id=tid, events=events, extra_claims=sc.get("extra_claims") or []
                            )
                    return await run_v06_decision_quality(
                        db, tenant_id=tid, events=events, extra_claims=sc.get("extra_claims") or []
                    )

            rpt1 = await _run_once()
            rpt2 = await _run_once()
            deterministic = rpt1["content_fingerprint"] == rpt2["content_fingerprint"]

            actual_disputed = rpt1["consensus"]["outcome"] == "disputed"
            expected_disputed = bool(sc["expect_disputed"])
            if expected_disputed and actual_disputed:
                tp += 1
            elif not expected_disputed and actual_disputed:
                fp += 1
            elif not expected_disputed and not actual_disputed:
                tn += 1
            else:
                fn += 1

            checks = {"deterministic_fingerprint": deterministic}
            if "expect_outcome" in sc:
                checks["outcome_match"] = rpt1["consensus"]["outcome"] == sc["expect_outcome"]
            if "expect_evidence_status" in sc:
                checks["evidence_status_match"] = rpt1["consensus"]["evidence_status"] == sc["expect_evidence_status"]
            if "expect_challenge_status" in sc:
                checks["challenge_status_match"] = rpt1["independent_challenge"]["challenge_status"] == sc["expect_challenge_status"]
            if "expect_severity" in sc:
                checks["severity_match"] = rpt1["risk_intelligence"]["severity"] == sc["expect_severity"]
            if "expect_confidence_lt" in sc:
                checks["confidence_lt"] = rpt1["risk_intelligence"]["confidence"] < sc["expect_confidence_lt"]
            if "expect_confidence_gte" in sc:
                checks["confidence_gte"] = rpt1["risk_intelligence"]["confidence"] >= sc["expect_confidence_gte"]
            if "expect_min_duplicate_ids" in sc:
                checks["duplicates_detected"] = rpt1["evidence_intelligence"]["duplicate_event_ids"] >= sc["expect_min_duplicate_ids"]
            if sc.get("expect_malformed_ts"):
                checks["malformed_ts_flagged"] = bool(rpt1["evidence_intelligence"]["malformed_timestamp_event_ids"])
            if sc.get("expect_missing_ts"):
                checks["missing_ts_flagged"] = bool(rpt1["evidence_intelligence"]["missing_timestamp_event_ids"])

            checks["ref_audit_valid"] = bool(rpt1["independent_challenge"]["agent_ref_audit"]["valid"])
            checks["safety_invariants"] = (
                rpt1["enforcement_enabled"] is False
                and rpt1["enforcement_executed"] is False
                and rpt1["is_simulated"] is True
                and rpt1["can_self_approve"] is False
            )

            results.append({
                "id": sc["id"],
                "category": sc["category"],
                "passed": all(checks.values()),
                "checks": checks,
                "actual": {
                    "outcome": rpt1["consensus"]["outcome"],
                    "evidence_status": rpt1["consensus"]["evidence_status"],
                    "challenge_status": rpt1["independent_challenge"]["challenge_status"],
                    "severity": rpt1["risk_intelligence"]["severity"],
                    "confidence": rpt1["risk_intelligence"]["confidence"],
                    "fingerprint": rpt1["content_fingerprint"],
                },
            })
    finally:
        await engine.dispose()

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    return {
        "dataset_id": dataset["dataset_id"],
        "fixture_sha256": fixture_sha256,
        "scenario_count": len(results),
        "scenarios_passed": sum(1 for r in results if r["passed"]),
        "dispute_detection_confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "metrics": {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
        },
        "results": results,
        "synthetic_only": True,
    }


if __name__ == "__main__":
    summary = asyncio.run(evaluate_all())
    print(json.dumps(summary, indent=2))
