# PhantomNet Failure Modes Catalog

| Failure Mode | Observed Behaviour | Safeguard |
| --- | --- | --- |
| Redis unavailable | `SharedRuntimeState` sets `degraded_to_local=True` and falls back locally | Explicit `state_mode()`; no crash |
| Primary LLM outage / 429 | `ProviderFailoverPool` opens circuit, falls back to secondary or deterministic planner | Secret-free error messages; single-probe `half_open` |
| Worker crash mid-task | Lease expires in PostgreSQL | Reclaimed safely; idempotency prevents duplicate side effects |
| Unsupported AI hypothesis | `evaluate_qa_gate()` returns `verdict="reject"` | Never silently promoted to `verified_fact` |
| Self-approval attempt | `PermissionError` / `SelfApprovalForbiddenError` (`403`) | Enforced on decisions and recovery plans |
| Missing recovery evidence | `RecoveryPlanError` (`400`) | Recovery cannot be marked `verified` without evidence |
| Contradictory knowledge | `detect_knowledge_conflicts()` flags opposing polarity pairs | Preserves both records visibly |
| Corrupt backup dump | `pg_restore` exits non-zero | Drill fails loudly |
