#!/usr/bin/env python3
"""PhantomNet V0.3 deterministic offline throughput & confusion-matrix benchmark.

Strictly synthetic/offline (`is_synthetic=True`, `enforcement_enabled=False`,
`enforcement_executed=False`). Never claims synthetic metrics equal real-world
detection accuracy.
"""

from __future__ import annotations

import json
import time
from uuid import uuid4

from backend_api.audit_log_collector.integrity import (
    GENESIS_HASH,
    append_record,
    create_audit_checkpoint,
    verify_chain,
)
from backend_api.traffic_intel.intrusion_detectors import (
    correlate_attack_chains,
    detect_port_scanning,
    detect_unusual_outbound_transfer,
    detect_web_exploitation,
)
from backend_api.traffic_intel.models import NormalizedTrafficEvent
from backend_api.traffic_intel.ssh_detection import detect_ssh_incidents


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
        provenance="v03_synthetic_benchmark",
        scenario="v03_offline_benchmark",
    )


def _metrics(tp: int, fp: int, tn: int, fn: int) -> dict:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
    }


def main() -> int:
    tid = uuid4()

    # 1. Domain evaluation matrix (2 labelled positive + 2 labelled negative cases per domain)
    domain_cases = {
        "ssh": [
            (
                True,
                [_ev(tid, f"sb-{i}", f"2026-12-25T08:00:0{i}Z", "198.51.100.1", "h1", meta={"outcome": "ssh_auth_failed", "dest_port": 22}) for i in range(6)]
                + [_ev(tid, "sb-ok", "2026-12-25T08:00:30Z", "198.51.100.1", "h1", meta={"outcome": "ssh_auth_accepted", "dest_port": 22})],
            ),
            (
                True,
                [_ev(tid, f"sf-{i}", f"2026-12-25T08:05:0{i}Z", "198.51.100.2", "h1", meta={"outcome": "ssh_auth_failed", "dest_port": 22}) for i in range(6)],
            ),
            (False, [_ev(tid, "sn-1", "2026-12-25T08:10:01Z", "192.0.2.1", "h1", meta={"outcome": "ssh_auth_accepted", "dest_port": 22})]),
            (
                False,
                [_ev(tid, "sn-2", "2026-12-25T08:11:01Z", "192.0.2.2", "h1", meta={"outcome": "ssh_auth_failed", "dest_port": 22})]
                + [_ev(tid, "sn-3", "2026-12-25T08:11:10Z", "192.0.2.2", "h1", meta={"outcome": "ssh_auth_accepted", "dest_port": 22})],
            ),
        ],
        "web": [
            (True, [_ev(tid, "wa-1", "2026-12-25T09:00:01Z", "203.0.113.1", "w1", proto="HTTPS", meta={"http_method": "GET", "http_status": 404, "request_path": "/../../etc/passwd"})]),
            (True, [_ev(tid, f"wa-p{i}", f"2026-12-25T09:01:0{i}Z", "203.0.113.2", "w1", proto="HTTPS", meta={"http_method": "GET", "http_status": 404, "request_path": f"/p{i}"}) for i in range(6)]),
            (False, [_ev(tid, "wn-1", "2026-12-25T09:02:01Z", "192.0.2.3", "w1", proto="HTTPS", meta={"http_method": "GET", "http_status": 200, "request_path": "/overview"})]),
            (False, [_ev(tid, "wn-2", "2026-12-25T09:03:01Z", "192.0.2.4", "w1", proto="HTTPS", meta={"http_method": "GET", "http_status": 404, "request_path": "/favicon.ico"})]),
        ],
        "port_scan": [
            (True, [_ev(tid, f"ps-1-{i}", f"2026-12-25T10:00:0{i}Z", "198.51.100.3", "h2", meta={"dest_port": 100 + i}) for i in range(9)]),
            (True, [_ev(tid, f"ps-2-{i}", f"2026-12-25T10:01:0{i}Z", "198.51.100.4", "h2", meta={"dest_port": 200 + i}) for i in range(10)]),
            (False, [_ev(tid, "pn-1", "2026-12-25T10:02:01Z", "192.0.2.5", "h2", meta={"dest_port": 443})]),
            (False, [_ev(tid, "pn-2", "2026-12-25T10:02:05Z", "192.0.2.5", "h2", meta={"dest_port": 80})]),
        ],
        "exfil": [
            (True, [_ev(tid, "ex-1", "2026-12-25T11:00:01Z", "int-1", "203.0.113.9", direction="outbound", meta={"bytes_sent": 60_000_000})]),
            (True, [_ev(tid, "ex-2a", "2026-12-25T11:01:01Z", "int-2", "203.0.113.9", direction="outbound", meta={"bytes_sent": 30_000_000}), _ev(tid, "ex-2b", "2026-12-25T11:01:30Z", "int-2", "203.0.113.9", direction="outbound", meta={"bytes_sent": 25_000_000})]),
            (False, [_ev(tid, "en-1", "2026-12-25T11:02:01Z", "int-3", "203.0.113.9", direction="outbound", meta={"bytes_sent": 100_000})]),
            (False, [_ev(tid, "en-2", "2026-12-25T11:02:05Z", "int-4", "203.0.113.9", direction="outbound", meta={"bytes_sent": 5_000_000})]),
        ],
    }

    detectors = {
        "ssh": lambda evs: bool(detect_ssh_incidents(evs)["incidents"]),
        "web": lambda evs: bool(detect_web_exploitation(evs)),
        "port_scan": lambda evs: bool(detect_port_scanning(evs)),
        "exfil": lambda evs: bool(detect_unusual_outbound_transfer(evs)),
    }

    per_domain = {}
    agg = [0, 0, 0, 0]
    for name, cases in domain_cases.items():
        tp = fp = tn = fn = 0
        for expected_pos, evs in cases:
            predicted_pos = detectors[name](evs)
            if expected_pos and predicted_pos:
                tp += 1
            elif not expected_pos and predicted_pos:
                fp += 1
            elif not expected_pos and not predicted_pos:
                tn += 1
            else:
                fn += 1
        per_domain[name] = _metrics(tp, fp, tn, fn)
        agg[0] += tp
        agg[1] += fp
        agg[2] += tn
        agg[3] += fn

    # 2. Throughput & latency benchmark (500 synthetic events)
    bulk = [
        _ev(
            tid,
            f"blk-{i}",
            f"2026-12-25T12:{(i // 60) % 60:02d}:{i % 60:02d}Z",
            f"198.51.100.{(i % 20) + 1}",
            f"srv-{(i % 5) + 1}",
            meta={"dest_port": 22 if i % 3 == 0 else 443, "outcome": "ssh_auth_failed" if i % 3 == 0 else "normal"},
        )
        for i in range(500)
    ]

    t0 = time.perf_counter()
    chain_out = correlate_attack_chains(bulk)
    chain_ms = (time.perf_counter() - t0) * 1000.0
    eps = round(len(bulk) / max(chain_ms / 1000.0, 1e-6), 1)

    # 3. Audit-chain sign + checkpoint + verify timing (200 records)
    key = "v03-bench-hmac-key-0123456789abcdef"
    prev = GENESIS_HASH
    audit_recs = []
    ta = time.perf_counter()
    for i in range(200):
        r = append_record(f"aud-{i}", "bench", "ev", {"i": i}, previous_hash=prev, signing_key=key, signature_key_id="bk")
        audit_recs.append(r.as_dict())
        prev = r.record_hash
    cp = create_audit_checkpoint(audit_recs, signing_key=key, signature_key_id="bk")
    ok = verify_chain(
        audit_recs,
        signing_key=key,
        require_signature=True,
        expected_key_id="bk",
        expected_count=cp["record_count"],
        expected_tail_hash=cp["tail_hash"],
    )
    audit_ms = (time.perf_counter() - ta) * 1000.0

    print(
        json.dumps(
            {
                "is_synthetic": True,
                "note": "Synthetic benchmark only; not real-world detection accuracy.",
                "per_domain_metrics": per_domain,
                "aggregate_metrics": _metrics(*agg),
                "performance": {
                    "bulk_event_count": len(bulk),
                    "correlate_attack_chains_ms": round(chain_ms, 3),
                    "events_per_second": eps,
                    "findings_emitted": len(chain_out["findings"]),
                    "chains_emitted": chain_out["chain_count"],
                    "audit_200_sign_and_verify_ms": round(audit_ms, 3),
                    "audit_chain_valid": ok,
                },
                "enforcement_enabled": False,
                "enforcement_executed": False,
            },
            indent=2,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
