# PhantomNet V1.0 RC — Data Integrity, Error Handling & Recovery

- **Deterministic identity:** Every V0.6/V0.7 decision report carries both a unique `report_id` and a canonical SHA-256 `content_fingerprint` (`[:24]`) verified identical across repeated runs (`14/14` scenarios).
- **Timestamp & duplicate integrity:** Malformed and missing timestamps are preserved, flagged (`malformed_timestamp_event_ids`, `missing_timestamp_event_ids`), and never crash `ssh_detection.py` or `intrusion_detectors.py`. Duplicate event IDs are tracked explicitly via `duplicate_event_id_list`.
- **Evidence-reference audit:** `_audit_evidence_references()` independently verifies report `evidence_refs` and per-agent `evidence_references` against supplied `events_by_id`.
- **Restart persistence:** Verified via file-backed SQLite engine disposal and recreation in V0.5, V0.6, V0.7, and V0.9 test suites.
- **Graceful error handling & recovery:**
  - Partial agent failures (`dns_intelligence` crash) are isolated; remaining 8 agents complete cleanly and the report records `outcome="disputed"` with `partial_agent_failure`.
  - Frontend `UnifiedInvestigationHub.jsx` uses `mountedRef`, `reqSeqRef`, double-submit guards, `role="alert"` error banners, and `role="status" aria-live="polite"` status feedback.
  - Negative `offset` query params return HTTP `422`.
