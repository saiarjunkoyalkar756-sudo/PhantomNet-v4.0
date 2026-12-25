# PhantomNet V2.3 — Agent Integration

- Replayed multi-source events flow straight into `POST /v06/analyze` → `run_v06_decision_quality()` → `run_v05_investigation()` → `run_unified_defence_core()` (all 9 specialist agents, deterministic mode).
- Partial agent failures remain isolated and visible as `partial_agent_failure` / `disputed`.
- Zero duplicate agents or orchestration services introduced.
