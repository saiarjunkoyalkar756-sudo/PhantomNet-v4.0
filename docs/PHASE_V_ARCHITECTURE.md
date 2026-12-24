# Phase V — Autonomous Defence & Production Architecture

> **Status:** Local single-node alpha architecture extended with simulation-only evaluation (`evaluation.py`) and versioned integration contracts (`integration_contracts.py`). Zero database migrations; zero live cyber enforcement.

## 1. Conceptual 12-Step Defence Lifecycle (Simulation-Only)
1. Telemetry source contracts (`telemetry.synthetic_fixture`, `telemetry.authorized_import` — read-only contract)
2. Event normalization (canonical synthetic records)
3. Deterministic event correlation
4. Deterministic rule analysis
5. AI-assisted investigation summary
6. Evidence collection & SHA-256 provenance hashing
7. Explicit separation of `verified_facts` vs `ai_hypothesis` + uncertainty notes
8. Policy evaluation (`governance/policy.py`)
9. Human authorization gate (agent self-approval blocked via `SelfApprovalForbiddenError`)
10. Simulated response decision (`response.simulation_ledger`, `enforcement_enabled=false`)
11. Simulated outcome verification (`is_simulated=true`, `enforcement_executed=false`)
12. Lessons learned persisted to tenant-scoped `MemoryRecordRow`

## 2. Structural Safety Guarantee
`IntegrationContract.validate_outcome()` raises `SimulationInvariantViolationError` if any `simulation_only` adapter attempts to claim `is_simulated=False` or `enforcement_executed=True`.
