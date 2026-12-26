#!/usr/bin/env python3
"""Reproducible V0.5 independent synthetic evaluation script.

Covers:
  - SSH authentication patterns
  - Web security events
  - Synthetic network scan records
  - Synthetic exfiltration indicators
  - Multi-stage attack-chain reconstruction
  - Benign activity & false-positive cases
  - Missing/malformed timestamps
  - Contradictory/insufficient evidence (QA rejection)

Strictly synthetic/offline (`is_synthetic=True`, `enforcement_enabled=False`,
`enforcement_executed=False`). Does NOT claim real-world detection accuracy.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from uuid import uuid4

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend_api.runtime.v05_investigation_engine import (  # noqa: E402
    build_attack_chain_reconstruction,
    build_evidence_intelligence_graph,
)
from backend_api.traffic_intel.intrusion_detectors import (
    correlate_attack_chains,
    detect_port_scanning,
    detect_unusual_outbound_transfer,
    detect_web_exploitation,
)
from backend_api.traffic_intel.models import NormalizedTrafficEvent
from backend_api.traffic_intel.ssh_detection import detect_ssh_incidents, validate_incident_claims


def _ev(tid, eid: str, ts: str, src: str, dst: str, *, proto="TCP", direction="inbound", meta=None):
    return NormalizedTrafficEvent(
        event_id=eid,
        tenant_id=tid,
        timestamp=ts,
        source_id=src,
        destination_id=dst,
        protocol_label=proto,
        event_category="connection",
        direction=direction,
        metadata=dict(meta or {}),
        is_synthetic=True,
        provenance="v05_independent_eval",
        scenario="v05_eval",
    )


def _metrics(tp: int, fp: int, tn: int, fn: int) -> dict:
    p = tp / (tp + fp) if (tp + fp) else 0.0
    r = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4), "fpr": round(fpr, 4)}


def main() -> int:
    tid = uuid4()
    tp = fp = tn = fn = 0
    coverage: dict[str, str] = {}

    cases = [
        ("ssh_bruteforce_success", True, lambda: bool(detect_ssh_incidents(
            [_ev(tid, f"ev-sb-{i}", f"2026-12-25T08:00:0{i}Z", "198.51.100.11", "h-e1", meta={"outcome": "ssh_auth_failed", "dest_port": 22}) for i in range(6)]
            + [_ev(tid, "ev-sb-ok", "2026-12-25T08:00:40Z", "198.51.100.11", "h-e1", meta={"outcome": "ssh_auth_accepted", "dest_port": 22})]
        )["incidents"])),
        ("ssh_benign_typo", False, lambda: bool(detect_ssh_incidents(
            [_ev(tid, "ev-st-1", "2026-12-25T08:05:00Z", "192.0.2.11", "h-e1", meta={"outcome": "ssh_auth_failed", "dest_port": 22})]
            + [_ev(tid, "ev-st-ok", "2026-12-25T08:05:10Z", "192.0.2.11", "h-e1", meta={"outcome": "ssh_auth_accepted", "dest_port": 22})]
        )["incidents"])),
        ("web_traversal", True, lambda: bool(detect_web_exploitation(
            [_ev(tid, "ev-wb-1", "2026-12-25T08:10:00Z", "203.0.113.11", "w-e1", proto="HTTPS", meta={"http_method": "GET", "http_status": 404, "request_path": "/../../etc/passwd"})]
        ))),
        ("web_benign", False, lambda: bool(detect_web_exploitation(
            [_ev(tid, "ev-wb-n", "2026-12-25T08:11:00Z", "192.0.2.12", "w-e1", proto="HTTPS", meta={"http_method": "GET", "http_status": 200, "request_path": "/home"})]
        ))),
        ("port_scan", True, lambda: bool(detect_port_scanning(
            [_ev(tid, f"ev-ps-{i}", f"2026-12-25T08:15:0{i}Z", "198.51.100.12", "h-e2", meta={"dest_port": 400 + i}) for i in range(9)]
        ))),
        ("port_scan_benign", False, lambda: bool(detect_port_scanning(
            [_ev(tid, "ev-ps-n", "2026-12-25T08:16:00Z", "192.0.2.13", "h-e2", meta={"dest_port": 443})]
        ))),
        ("exfil_burst", True, lambda: bool(detect_unusual_outbound_transfer(
            [_ev(tid, "ev-ex-1", "2026-12-25T08:20:00Z", "int-e1", "203.0.113.22", direction="outbound", meta={"bytes_sent": 55_000_000})]
        ))),
        ("exfil_benign", False, lambda: bool(detect_unusual_outbound_transfer(
            [_ev(tid, "ev-ex-n", "2026-12-25T08:21:00Z", "int-e2", "203.0.113.22", direction="outbound", meta={"bytes_sent": 200_000})]
        ))),
    ]

    for name, expected, runner in cases:
        pred = runner()
        if expected and pred:
            tp += 1
            coverage[name] = "TP"
        elif not expected and pred:
            fp += 1
            coverage[name] = "FP"
        elif not expected and not pred:
            tn += 1
            coverage[name] = "TN"
        else:
            fn += 1
            coverage[name] = "FN"

    # Multi-stage chain + evidence graph traceability
    src = "198.51.100.91"
    chain_evs = (
        [_ev(tid, f"ev-ch-s{i}", f"2026-12-25T09:00:0{i}Z", src, "srv-e", meta={"dest_port": 800 + i}) for i in range(9)]
        + [_ev(tid, f"ev-ch-f{i}", f"2026-12-25T09:01:0{i}Z", src, "srv-e", meta={"outcome": "ssh_auth_failed", "dest_port": 22}) for i in range(5)]
        + [_ev(tid, "ev-ch-ok", "2026-12-25T09:01:30Z", src, "srv-e", meta={"outcome": "ssh_auth_accepted", "dest_port": 22})]
        + [_ev(tid, "ev-ch-ex", "2026-12-25T09:02:00Z", src, "203.0.113.91", direction="outbound", meta={"bytes_sent": 60_000_000})]
    )
    ch_out = correlate_attack_chains(chain_evs)
    rec = build_attack_chain_reconstruction(chain_evs, ch_out["findings"], ch_out["chains"])
    graph = build_evidence_intelligence_graph(
        investigation_id="inv-eval-v05",
        events=chain_evs,
        findings=ch_out["findings"],
        chains=ch_out["chains"],
        agent_results=[],
    )
    observed_edges = [e for e in graph["edges"] if e["relation_kind"] == "observed"]
    inferred_edges = [e for e in graph["edges"] if e["relation_kind"] == "inferred"]

    # Missing / malformed timestamp handling
    ts_rec = build_attack_chain_reconstruction(
        [
            _ev(tid, "ev-bad-ts", "invalid-ts", "198.51.100.1", "h1"),
            _ev(tid, "ev-ok-ts", "2026-12-25T10:00:00Z", "198.51.100.1", "h1"),
        ],
        [],
        [],
    )

    # Contradictory evidence rejected by QA
    fail_ev = _ev(tid, "ev-fail-only", "2026-12-25T10:05:00Z", "198.51.100.2", "h1", meta={"outcome": "ssh_auth_failed", "dest_port": 22})
    qa_res = validate_incident_claims(
        [{"claim_id": "clm-bad", "claim_type": "compromise_suspected", "statement": "Compromised", "supporting_event_ids": ["ev-fail-only"]}],
        {"ev-fail-only": fail_ev},
    )

    print(
        json.dumps(
            {
                "is_synthetic": True,
                "note": "Offline synthetic evaluation only; not real-world detection accuracy.",
                "calibration_limitation": "Sample size (8 domain cases + 1 chain + 2 edge cases) is insufficient for probability calibration.",
                "metrics": _metrics(tp, fp, tn, fn),
                "coverage": coverage,
                "attack_chain_reconstructed": ch_out["chain_count"] == 1,
                "attack_chain_stages": ch_out["chains"][0]["stages"] if ch_out["chains"] else [],
                "reconstruction_event_count": rec["event_count"],
                "evidence_graph_nodes": graph["node_count"],
                "observed_edge_count": len(observed_edges),
                "inferred_edge_count": len(inferred_edges),
                "malformed_timestamp_flagged": ts_rec["timestamp_warnings"] == ["ev-bad-ts"],
                "contradictory_claim_rejected_by_qa": qa_res["verdict"] == "reject",
                "enforcement_enabled": False,
                "enforcement_executed": False,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
