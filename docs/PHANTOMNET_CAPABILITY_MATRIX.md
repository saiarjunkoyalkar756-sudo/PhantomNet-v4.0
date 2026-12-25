# PhantomNet — Capability & Integration Matrix

**Date:** 2026-12-25  
**Level Achieved:** **LEVEL 1 — SIMULATION COMPLETE** (not Level 2/3 live defence)

| Subsystem | Key Files | Storage | API Prefix | Frontend Page | Integration Status | Mode |
| --- | --- | --- | --- | --- | --- | --- |
| **Auth / RBAC / Tenant Scoping** | `iam_service/policy.py`, `authStore.js` | PostgreSQL | `/api/auth/*` | `Login`, `TopBar` | Connected & Tested | Real |
| **LLM Providers & Failover** | `llm_client.py`, `provider_pool.py`, `provider_config_store.py` | Fernet `0600` file + `.env` | `/api/platform/providers/*` | `ModelProvidersPage` | Connected & Tested | Real (with deterministic fallback) |
| **Durable Agent Runtime & DAG** | `runtime/durable_worker.py`, `dag_executor.py`, `engine.py`, `planner.py` | PostgreSQL | `/api/platform/tasks/*`, `/workflows/*` | `TasksSessionsPage`, `TaskDetailPage`, `WorkflowBuilderPage` | Connected & Tested | Real |
| **Traffic Intelligence** | `traffic_intel/{fixtures,models,pipeline,store}.py` | PostgreSQL `graph_nodes` | `/api/platform/traffic-intelligence/*` | `TrafficIntelligencePage` | Connected & Fixed (`unwrap`) | Synthetic Deterministic |
| **Evidence Explorer** | `evidence_explorer/service.py` | PostgreSQL `graph_nodes` | `/api/platform/evidence/*` | `EvidenceExplorerPage` | Connected & Fixed (`unwrap`) | Real DB / Synthetic Inputs |
| **Investigations** | `runtime/investigation.py` | PostgreSQL `graph_nodes` | `/api/platform/investigations/*` | `InvestigationsWorkspacePage` | Connected & Fixed (`unwrap`) | Simulation-Only |
| **Multi-Agent Orchestration** | `runtime/multi_agent.py`, `orchestration_contract.py`, `autonomous_dispatch.py` | PostgreSQL `graph_nodes` + `task_sessions` | `/api/platform/multi-agent/*` | `MultiAgentWorkspacePage` | Connected & Fixed (`unwrap`) | Simulation-Only |
| **Knowledge & Memory** | `runtime/memory_service.py`, `knowledge_service.py` | PostgreSQL `memory_records` + `graph_nodes` | `/api/platform/memory/*`, `/knowledge/*` | `KnowledgeMemoryPage`, `StructuredKnowledgePanel` | Connected & Tested | Hybrid Keyword/Recency/Confidence |
| **Unified AI Defence Engine** | `runtime/ai_defence_engine.py`, `intelligence_engine.py` | PostgreSQL `graph_nodes` + `execution_events` | `/api/platform/defence-engine/*`, `/intelligence/run` | `DefenceReadinessPage` (`AIDefenceEnginePanel`) | Connected & Tested | Simulation-Only |
| **Governance & Approvals** | `governance/{models,policy,store,scenario_service,simulator}.py` | PostgreSQL | `/api/platform/decisions/*`, `/governance/*` | `DecisionsPage`, `DefenceReadinessPage` | Connected & Tested | Simulation-Only (`can_self_approve=false`) |
| **Recovery & Rollback** | `runtime/recovery_service.py` | PostgreSQL `graph_nodes` | `/api/platform/recovery/*` | `RecoveryWorkspacePage` | Connected & Tested | Simulation-Only |
| **Evaluation Lab (18 scenarios)** | `governance/evaluation.py`, `evaluation_lab.py` | PostgreSQL `graph_nodes` | `/api/platform/governance/evaluation-lab/*` | `EvaluationsDashboardPage` | Connected & Tested | Deterministic Synthetic Fixtures |
| **Observability & Metrics** | `runtime/observability.py`, `shared_state.py` | In-proc / optional Redis 7 | `/health`, `/ready`, `/metrics` | `ActivityLogsPage`, `OverviewPage` | Connected & Tested | Real |
| **Live Telemetry & Active Response** | `response_providers/*`, `telemetry/*` | Disabled by default | Contracts only | Status indicators | **Disabled by Design** | Level 3 Future Scope |
