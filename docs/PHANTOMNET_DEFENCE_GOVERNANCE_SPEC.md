# PhantomNet — Defence Governance Specification

**Mode:** Strictly simulation-only (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`).

## Decision Lifecycle
`DETECTED -> INVESTIGATING -> DECISION_PENDING -> APPROVAL_REQUIRED -> APPROVED_OR_REJECTED -> SIMULATED_EXECUTION -> VERIFICATION -> COMPLETED_OR_FAILED -> RECOVERY_IF_REQUIRED`

## Mandatory Governance Controls
1. **No self-approval:** `can_self_approve=False` enforced in `orchestration_contract.py`, `intelligence_engine.py`, and `ai_defence_engine.py`.
2. **Evidence-backed decisions:** Every proposal carries `supporting_evidence_refs`, `rationale`, `root_cause_hypothesis`, `requires_human_approval=True`, and `is_simulated=True`.
3. **Tenant isolation:** All API queries and `GraphNodeRow` reads/writes filter by `tenant_id`.
4. **Independent QA gate:** Rejects missing evidence, failed mandatory stages, or unsupported hypotheses; escalates contradictions.
5. **Immutable audit trail:** State transitions and engine runs append events via `ExecutionEventRepository`.
6. **Simulation-only adapters:** `endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, and `telemetry_replication` remain disabled by default.
