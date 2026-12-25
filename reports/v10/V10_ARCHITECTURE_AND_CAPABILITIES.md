# PhantomNet V1.0 RC — Architecture & Capability Inventory

## Logical Pipeline
```text
Synthetic / Sanitized Offline Events
  → Normalization & Provenance Tagging (backend_api/traffic_intel/)
  → Deterministic Detectors (ssh_detection.py, intrusion_detectors.py)
  → Unified 9-Agent Defence Core (defence_core.py, V0.4.1/V0.4.2)
  → Attack-Chain Reconstruction & D3 Evidence Graph (v05_investigation_engine.py, V0.5)
  → Decision Quality, Direct Ref Audit, Consensus & Risk Separation (v06_decision_quality.py, V0.6/V0.7)
  → Unified Investigation Hub & Evidence Explorer (V0.8/V0.9)
```

## Module Inventory
- **Runtime (`backend_api/runtime/`):** `defence_core.py`, `v05_investigation_engine.py`, `v06_decision_quality.py`, `ai_defence_engine.py`, `investigation.py`, `recovery_service.py`, `multi_agent.py`, `observability.py`, `shared_state.py`, `durable_worker.py`.
- **Traffic Intel (`backend_api/traffic_intel/`):** `models.py`, `pipeline.py`, `store.py`, `fixtures.py`, `log_replay.py`, `ssh_detection.py`, `ssh_incident_service.py`, `intrusion_detectors.py`, `network_intelligence.py`, `shadow_ingestor.py`.
- **Platform UI (`dashboard_frontend/src/components/platform/`):** `UnifiedInvestigationHub.jsx`, `V06DecisionQualityPanel.jsx`, `V05InvestigationPanel.jsx`, `DefenceCorePanel.jsx`, `SshIncidentsPanel.jsx`, `AIDefenceEnginePanel.jsx`, `NetworkIntelligencePanel.jsx`, `InteractiveGraphCanvas.jsx`, `StructuredKnowledgePanel.jsx`, `PlatformBadges.jsx`.
- **Evaluators (`scripts/`):** `evaluate_v07_independent.py` (`n=14`), `evaluate_v05_suite.py` (`n=8`), `evaluate_ssh_heldout.py`, `benchmark_v03_offline.py`.
