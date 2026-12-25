# PhantomNet Autonomous Defence Acceptance Matrix (Simulation-Only)

> **Scope:** Strictly synthetic data & simulated outcomes (`enforcement_enabled=false`). Simulation success does **not** prove real-world attack prevention.

| # | Autonomous Defence Gate | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Unified investigation lifecycle | **Independently verified** | Phase AL/AP (`intelligence_engine.py`, 49/49 pytest at `4ce1e0b`) |
| 2 | Evidence provenance | **Independently verified** | Append-only `ExecutionEventRow`, merged `evidence_ids` |
| 3 | Facts vs hypotheses separation | **Independently verified** | `investigation.py` + `knowledge_service.py` (no silent promotion) |
| 4 | Multi-agent orchestration | **Independently verified** | 11 roles, `SharedInvestigationContext`, persisted handoffs (Phase W/AM) |
| 5 | QA & governance | **Independently verified** | `evaluate_qa_gate()` (`pass/reject/escalate`) |
| 6 | Approval safeguards | **Independently verified** | Non-self approval enforced; `can_self_approve=False` |
| 7 | Recovery planning | **Independently verified** | `recovery_service.py` + `/recovery` UI |
| 8 | Recovery verification | **Independently verified** | Mandatory verification evidence required |
| 9 | Continuous evaluation | **Independently verified** | 18-scenario v1.0.0 lab (`evaluation_lab.py`), zero-denominator safe |
| 10 | Safe integration architecture | **Independently verified** | Versioned contracts (`integration_contracts.py`), `enforcement_enabled=false` |
