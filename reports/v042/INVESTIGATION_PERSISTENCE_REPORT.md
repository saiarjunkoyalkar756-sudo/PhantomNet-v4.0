# PhantomNet V0.4.2 — Investigation Persistence Report

- Storage reuses existing `GraphNodeRow` (`graph_scope="defence_core_run"` and `graph_scope="ssh_incident"`) and `ExecutionEventRepository` — **zero new database migrations**.
- File-backed SQLite restart persistence test (`tests/test_v042_integration_acceptance.py`):
  1. Ingested multi-domain events (firewall scan + SSH + nginx web + Zeek DNS).
  2. Executed `POST /api/platform/traffic-intelligence/core/analyze?use_llm=true`.
  3. Disposed DB engine (**simulated process restart**) and created a new engine/app pointing at the same file.
  4. Retrieved run via `GET /api/platform/traffic-intelligence/core/runs` — exact `investigation_id`, `agent_count=9`, and `evidence_refs` matched.
- Cross-tenant `GET /core/runs` returned `total=0` for a separate tenant.
