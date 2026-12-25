# PhantomNet V0.7 — Reliability & Determinism Report

## Improvements Implemented
1. **Deterministic `content_fingerprint`:** Canonical SHA-256 hash (`[:24]`) computed over sorted events, consensus outcome/confidence, severity/risk score, challenge status/types, and disagreement types. Independent of ephemeral `report_id` and `created_at`.
2. **Malformed timestamp resilience:** Hardened `_parse_ts()` in both `ssh_detection.py` and `intrusion_detectors.py` so malformed or empty timestamps never raise `ValueError`; invalid timestamps sort last and are explicitly reported in `malformed_timestamp_event_ids` / `missing_timestamp_event_ids`.
3. **Direct evidence-reference audit:** `_audit_evidence_references()` independently checks both `v05_report.evidence_refs` and each agent's `evidence_references` against supplied `events_by_id`.
4. **Pagination & validation:** Added `offset: int = Query(default=0, ge=0)` to `GET /api/platform/traffic-intelligence/v06/reports` with HTTP `422` on negative offsets and strict tenant scoping.
5. **Partial failure isolation:** When `dns_intelligence` fails, the remaining 8 agents complete cleanly and the report records `outcome="disputed"` with `partial_agent_failure` without corrupting persistence.

## Verification Coverage
- Covered by `tests/test_v07_trust_reliability.py`:
  - Direct report & agent fabricated-ref rejection (`agent_ref_audit.valid is False`)
  - Missing, malformed, and duplicate timestamp ID traceability
  - Repeated-run determinism (`report_id` differs, `content_fingerprint` identical) + spies on all 4 live adapters/transports
  - API `limit`/`offset` pagination, `422` validation, and cross-tenant isolation
- Covered by `scripts/evaluate_v07_independent.py`: repeated-run determinism across all 14 independent synthetic scenarios (`14/14` matched).
