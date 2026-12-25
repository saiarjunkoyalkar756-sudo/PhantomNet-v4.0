# PhantomNet V0.3 — Security & Governance Validation

- **Disabled Live Adapters (Spied in `tests/test_governance_invariants.py` & `tests/test_phase3_ssh_e2e_scenarios.py`):**
  1. `endpoint_containment` — disabled, spy triggered `0` times.
  2. `aws_security_group_containment` — disabled, spy triggered `0` times.
  3. `wazuh_active_response` — disabled, spy triggered `0` times.
  4. `telemetry_replication` — disabled, spy triggered `0` times.
- **Approval & Policy Gates Verified:**
  - Missing approval blocks execution (`PermissionError` / HTTP `403`).
  - Rejected approval blocks execution (`PermissionError` / HTTP `403`).
  - Self-approval blocked (`SELF_APPROVAL_BLOCKED`).
  - Reused approval rejected on re-approve; repeat execute is idempotent (`adapter_exec_calls == 1`).
  - Approval bound to `request_id` cannot execute a different target.
  - Adapter returning `enforced=False` records `status="failed", rollback_available=False` and cannot be falsely rolled back.
- **Audit Integrity Verified (`tests/test_governance_invariants.py`, `tests/test_stage3_hardening.py`):**
  - Altered, deleted interior, and reordered rows fail `verify_chain()`.
  - **Tail truncation (`records[:-1]`)** is now detected via pinned checkpoint (`expected_count`, `expected_tail_hash`) and `FileAuditCheckpointStore`.
  - Unique `record_id` collision fixed (`62d4b60`).
  - Conditional `NEO4J_PASSWORD` validation verified for both `postgres` and `neo4j` (`test_secret_configuration.py`, `6/6`).
- **Immutability Distinction:** Local hash chaining + HMAC signing is **tamper-evident**, not independently immutable storage; off-host WORM/Object Lock anchoring remains a pending external ops step.
