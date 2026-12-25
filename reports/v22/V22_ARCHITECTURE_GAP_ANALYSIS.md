# PhantomNet V2.2 — Architecture Gap Analysis

## Coherence Assessment
The core intelligence stack (`unified_pipeline.py` → `defence_core.py` → `v05_investigation_engine.py` → `v06_decision_quality.py` → `traffic_intel_routes.py` → 5 UI workspaces) **does** form one coherent architecture with clear tenant scoping, capability guards (`39/39`), and zero duplicated storage tables.

## Key Architectural Gaps
1. **Single-table JSON overloading (`GraphNodeRow`):** V0.5 reports, V0.6 decision reports, V1.2 analyst notes, V1.3 lifecycle decisions, and V1.4 copilot decisions all store JSON blobs in `GraphNodeRow` under distinct `graph_scope` values. Clean for avoiding migrations in offline dev, **but** needs indexed relational tables or GIN indexes before high-volume Postgres production use.
2. **File-level concentration in `v06_decision_quality.py` (`~1,150` lines):** Holds consensus, challenge, completeness, notes, lifecycle, copilot, memory, and orchestration in one file. Maintainable today, candidate for modular split later.
3. **Deterministic vs. LLM split:** `use_llm=False` is the only tested path in V0.4–V2.1; real-LLM timeout, cost-cap, JSON-parse failure, and hallucination rates are unmeasured.
4. **No streaming / backpressure ingestion layer:** `unified_pipeline.py` processes in-memory batches only; real continuous ingestion needs durable queues, lag/drop metrics, and restart checkpoints.
5. **No external KMS / immutable audit sink:** Audit signing uses local HMAC keys; off-host tamper-evident storage is absent.
