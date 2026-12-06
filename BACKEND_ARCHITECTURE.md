# PhantomNet v4.0 — Backend Architecture & Feature Reference

> **Scope:** Complete structural inventory and feature breakdown of `backend_api/` in `PhantomNet-v4.0`, verified against `backend_api/gateway_service/main.py`, `backend_api/gateway_service/enterprise_routes.py`, `backend_api/soar_engine/governed_api.py`, `backend_api/iam_service/api.py`, and `deploy/self-hosted/docker-compose.yml`.

---

## 1. Runtime Topology (Self-Hosted Stack)

Instead of running dozens of separate Python containers, PhantomNet v4.0 consolidates its active API surface into **one unified FastAPI control plane (`gateway-service`)** backed by 5 infrastructure containers in `deploy/self-hosted/docker-compose.yml`:

| Service | Role |
| :--- | :--- |
| **`gateway-service`** | Unified FastAPI + Uvicorn backend (`backend_api/gateway_service/main.py`) |
| **`postgres`** | Primary relational store (SIEM logs, rules, users, remediation actions, audit blocks, keys, webhooks) |
| **`redis`** | Ephemeral replay/nonce cache, rate limiting, and pub/sub |
| **`redpanda`** | Kafka-compatible streaming event bus |
| **`neo4j`** | Graph database for attack paths & entity relationships |
| **`prometheus`** | Metrics scraping & runtime observability |

---

## 2. Backend Directory Structure (`backend_api/`)

```text
backend_api/
├── gateway_service/                 # ACTIVE ENTRYPOINT & API ROUTERS (17 .py files)
│   ├── main.py                      # FastAPI app, lifespan, WebSockets, Threat Hunting, Alerts, router mounts
│   ├── enterprise_routes.py         # /api/enterprise/* unified SOC, SIEM, AI, Network, AppSec, SOAR, BAS, Forensics
│   ├── behavioral_ml.py             # Layer 1 AI: pure-stdlib ML anomaly scoring & 0-100 entity risk
│   ├── llm_client.py                # Layer 2 AI: Gemini/OpenAI/Ollama client + secret scrubbing + XML log wrapper
│   ├── investigation_agent.py       # Layer 3 AI: bounded 4-step read-only investigation agent
│   ├── soar_playbooks.py            # Declarative approval-bound SOAR playbooks (pb-*) & ticketing payloads
│   ├── agent_api.py                 # WebSocket /ws/agent-events
│   ├── agent_command_api.py         # Agent command dispatch (/{agent_id}/command)
│   ├── orchestrator_api.py          # /threats & internal orchestrator hooks
│   ├── api_ecosystem.py             # Internal analytics/digest/GraphQL compatibility routes
│   ├── admin.py                     # /admin proxy/admin routes
│   └── websocket_manager.py         # Active WS connection & broadcast manager
│
├── iam_service/                     # ACTIVE AUTH & RBAC (6 .py files)
│   ├── api.py                       # /api/auth/* (register, token, 2FA/TOTP, logout, /users/me)
│   ├── policy.py                    # Capability-based RBAC (`require_capability("alerts:read")`, etc.)
│   └── auth_methods.py              # JWT signing/verification & password hashing
│
├── soar_engine/                     # ACTIVE GOVERNED CONTAINMENT & ADAPTERS (15 .py files)
│   ├── governed_api.py              # /api/soar/governed-containment/* (requests, preflight, execute, rollback, policy, kill-switch)
│   ├── governed_containment.py      # Approval-bound containment workflow & state transitions
│   ├── auto_response_tier.py        # Tiered auto-response policy engine
│   ├── autonomous_defense.py        # Policy-gated defense decision evaluator
│   ├── wazuh_active_response_adapter.py / wazuh_response_receipts.py
│   ├── aws_security_group_adapter.py / endpoint_containment_adapter.py / local_enforcement.py
│   └── response_adapter_router.py / response_automation.py / response_providers.py
│
├── ai_agent_orchestrator/           # ACTIVE TRIAGE COPILOT + BOUNDARY-LOCKED LEGACY MAIN (4 .py files)
│   ├── triage_copilot.py            # TriageCopilot (deterministic + LLM) & translate_nl_to_siem_query()
│   ├── agent_brain.py               # Legacy helper
│   └── main.py                      # LOCKED: fails closed at ASGI boundary (test_legacy_ai_agent_orchestrator_boundary.py)
│
├── siem_ingest_service/             # ACTIVE SIEM NORMALIZATION, SIGMA & CORRELATION (7 .py files)
│   ├── rule_engine.py               # normalize_log_record (CEF/LEEF/Syslog/JSON/Wazuh/Suricata), SiemRuleEngine, SiemCorrelationEngine
│   └── clickhouse_sink.py           # ClickHouse MergeTree DDL schema & optional external analytics sink
│
├── threat_intelligence_service/     # ACTIVE IOC STORE & OSINT CLIENTS (13 .py files)
│   ├── ioc_analyzer.py              # ThreatIntelStore, assess_ioc, MISP & STIX 2.x bundle parsers
│   └── clients/                     # AbuseIPDB, AlienVault OTX, Censys, Google Cloud Security, MISP, Shodan, VirusTotal
│
├── networking/                      # ACTIVE NETWORK TELEMETRY & TLS/SCAN INSPECTOR (4 .py files)
│   ├── telemetry_analyzer.py        # Flow & DNS Shannon entropy analysis, segmentation policy checks
│   └── tls_pcap_inspector.py        # JA3/TLS inspection & port-scan detection
│
├── attack_graph_engine/             # ACTIVE ATTACK PATH ANALYSIS (7 .py files)
│   ├── enterprise_path_analyzer.py  # GraphEdge & analyze_attack_graph()
│   └── governed_attack_paths.py / graph_model.py / graph_schema.py
│
├── cloud_security_service/          # Cloud resource posture evaluator (`CloudPostureEngine`)
├── compliance_service/              # Framework evaluator (`evaluate_compliance_framework`)
├── forensics_engine/                # Chain-of-custody verification (`verify_forensic_artifact`)
├── honeypot_service/                # Deception event normalizer (`normalize_event`)
├── bas_engine/                      # Breach & Attack Simulation (`BASELINE_SCENARIOS`)
├── sandbox_service/                 # Static artifact analyzer (`inspect_artifact_statically`)
├── security/                        # AppSec posture (`AppSecPostureEngine`) & SSRF-guarded webhooks (`webhook_guard.py`)
├── vulnerability_scanner_service/   # Package dependency auditor (`audit_dependencies`)
│
├── shared/                          # SHARED INFRASTRUCTURE (53 .py files)
│   ├── database.py                  # SQLAlchemy ORM models, engine, SessionLocal
│   ├── tenant_metering.py           # SHA-256 ingestion API keys & per-tenant usage metering
│   ├── redis_client.py              # Redis client wrapper
│   ├── pqc_wrapper.py               # Crypto-agility / PQC handshake helpers
│   └── schemas.py / settings.py / secret_manager.py / rate_limiter.py / zero_trust_engine.py / merkle.py
│
├── core/                            # Core exceptions, structured logging, standard API response envelope
├── alembic/                         # Database schema & 18 versioned migrations (`alembic/versions/`)
│
└── [Retired / Standalone Legacy Directories]
    ├── ai_behavioral_engine/        # app.py & main.py locked closed by test_legacy_ai_behavioral_engine_boundary.py
    ├── alert_storage/, analyzer/, api_gateway/, asset_inventory/, asset_inventory_service/,
    │   audit_log_collector/, auto_response_engine/, autonomous_blue_team/, blockchain_service/,
    │   case_management_service/, chatbot_service/, command_dispatcher/, compliance_reporting_service/,
    │   correlation_engine/, dashboard_service/, dfir_toolkit/, endpoint_inventory_service/,
    │   event_normalizer/, event_stream_processor/, evidence_vault/, graph_intelligence_service/,
    │   lateral_movement_detector/, log_normalizer/, log_parsers/, log_service/, log_streaming/,
    │   microsegmentation_service/, mitre_attack_mapper/, phantomql_engine/, playbook_flow_builder/,
    │   plugin_marketplace/, plugins/, pnql_engine/, routes/, siem_integration_service/,
    │   soar_playbook_engine/, soc_copilot_service/, telemetry_ingestor/, threat_hunting_service/,
    │   threat_intelligence/, vulnerability_management_service/
    └── (Note: logic from several of these has been consolidated into gateway_service + domain engines above.)
```

---

## 3. Complete Backend Feature & API Matrix

### 3.1 Authentication, 2FA & RBAC (`iam_service/api.py`, prefix `/api/auth`)
* `POST /api/auth/register` — User & tenant registration
* `POST /api/auth/token` — JWT login
* `GET /api/auth/users/me` — Current authenticated principal profile
* `POST /api/auth/enable-2fa`, `POST /api/auth/verify-2fa`, `POST /api/auth/disable-2fa` — TOTP multi-factor authentication
* `POST /api/auth/logout` — Session invalidation
* Capability-based RBAC guard (`require_capability("alerts:read")`, etc.) enforcing tenant isolation across all enterprise routes

### 3.2 3-Layer AI SOC Architecture (`gateway_service/` + `ai_agent_orchestrator/`)
1. **Layer 1 — Pure-Stdlib ML Behavioral Detection (`behavioral_ml.py`):**
   * Entity burst z-score, DNS Shannon entropy (`shannon_entropy`), first-seen JA3 TLS fingerprint rarity, weighted suspicious command-line heuristics (`powershell -enc`, `/dev/tcp/`, `nc -e`, `certutil -urlcache`, etc.), and cumulative `0–100` entity risk scoring.
   * Automatically scores batches on `/api/enterprise/siem/evaluate` and `/api/enterprise/siem/ship`.
   * `GET /api/enterprise/ai/anomalies` — Lists recent behavioral anomalies and entity risk scores for the tenant.
2. **Layer 2 — Provider-Agnostic LLM Triage & NL-to-SIEM (`llm_client.py`, `triage_copilot.py`):**
   * Supports `gemini`, `openai`, and local `ollama` via pure-stdlib HTTP with automatic deterministic fallback when unconfigured or offline.
   * Prompt-injection mitigation (`<untrusted_log_data>` XML boundary) and secret scrubbing (`pn_ing_*`, `Bearer` tokens, `sk-*`, `AIza*`).
   * `POST /api/enterprise/ai/triage` — Deterministic + optional LLM-assisted alert triage (enforces deterministic `P1`/`P2` severity floors for `critical`/`high`).
   * `POST /api/enterprise/ai/nl-query` — Translates natural-language SOC questions into SIEM `severity`, `format`, and `search` filters and returns matching events.
3. **Layer 3 — Bounded Agentic Investigation Runner (`investigation_agent.py`):**
   * `POST /api/enterprise/ai/investigate` — Runs a bounded 4-step read-only tool trace (`query_siem_history` -> `enrich_threat_intel` -> `check_correlations_and_ml` -> `synthesize_verdict`), computes composite risk & verdict (`malicious` | `suspicious` | `benign`), and recommends an approval-bound `pb-*` SOAR playbook (`requires_human_approval=True`).

### 3.3 SIEM Ingestion, Sigma Rules, Correlation & Retention (`enterprise_routes.py`)
* `POST /api/enterprise/siem/evaluate` — Normalizes logs (`suricata_eve`, `cloudtrail`, `k8s_audit`, `cef`, `leef`, `syslog`, `wazuh`, `json`), evaluates Sigma-style rules, runs cross-source correlation, enriches Threat Intel, scores ML anomalies, dispatches webhooks, and anchors critical detections.
* `POST /api/enterprise/siem/ship` — External shipper endpoint authenticated via SHA-256 ingestion API key (`X-PhantomNet-Ingest-Key`), optional HMAC-SHA256 signature + nonce replay protection, and `X-PhantomNet-Batch-ID` deduplication.
* `GET /api/enterprise/siem/logs` — Query normalized SIEM logs by `format`, `severity`, and keyword `needle` (Postgres with in-memory fallback).
* `GET /api/enterprise/siem/rules`, `POST /api/enterprise/siem/rules`, `DELETE /api/enterprise/siem/rules/{rule_id}` — Manage built-in & custom tenant SIEM rules.
* `GET /api/enterprise/siem/correlations` — List active multi-stage correlated incidents.
* `GET /api/enterprise/siem/analytics/schema` — ClickHouse MergeTree DDL schema & sink status.
* `POST /api/enterprise/siem/retention/prune` — Prune old SIEM records by retention window and anchor an audit block.

### 3.4 Governed Containment & SOAR (`soar_engine/governed_api.py` + `enterprise_routes.py`)
* **Governed Containment (`/api/soar/governed-containment/*`):**
  * `POST/GET /requests`, `POST /requests/{id}/decision`, `GET /requests/{id}/preflight`, `POST /requests/{id}/execute`, `POST /requests/{id}/rollback`
  * `GET/PUT /auto-response/policy`, `POST /auto-response/kill-switch`
  * `GET/POST /autonomous-defense/policies`, `GET /autonomous-defense/decisions`, `POST /autonomous-defense/evaluate`
  * `POST /wazuh/receipts`, `GET /audit/verify`
  * `POST/GET /telemetry-credentials`, `POST /telemetry-credentials/{id}/revoke`
  * Defensive data governance: `/defensive-data/sources`, `/datasets`, `/evaluation-policies`, `/evaluations`, `/advisory-assessments`
* **Enterprise SOAR & Remediation (`/api/enterprise/*`):**
  * `GET /api/enterprise/soar/playbooks`, `POST /api/enterprise/soar/playbooks/{playbook_id}/execute`, `GET /api/enterprise/soar/executions`
  * `GET/POST /api/enterprise/remediation/actions`, `POST .../approve`, `POST .../rollback`

### 3.5 Threat Intelligence & Hunting
* `POST /api/enterprise/threat-intel/lookup` — Assess IP/domain/hash/URL IOCs
* `POST /api/enterprise/threat-intel/feeds/misp` & `POST /api/enterprise/threat-intel/feeds/stix` — Ingest MISP & STIX 2.x threat feeds
* `GET /api/enterprise/threat-intel/indicators` — List tenant IOC indicators
* `POST /api/threat-hunting/hunts/execute`, `GET/POST /api/threat-hunting/hunts/saved`, `POST /api/threat-hunting/hunts/saved/{hunt_id}/execute`, `GET /api/threat-hunting/hunts/automated`, `GET /api/threat-hunting/dashboard/summary`

### 3.6 Network Telemetry, Microsegmentation & TLS/Port-Scan Inspection
* `GET /api/enterprise/network/traffic` — Recent agent/network traffic snapshots
* `POST /api/enterprise/network/analyze` — Flow, DNS entropy, and segmentation rule analysis
* `POST /api/enterprise/network/tls-scan` — TLS/JA3 inspection & port-scan detection
* `GET/POST /api/enterprise/network/policies`, `DELETE /api/enterprise/network/policies/{policy_id}` — Microsegmentation policies

### 3.7 AppSec, Cloud, Compliance, Attack Graph & Forensics
* **AppSec & Sandbox:** `POST /api/enterprise/appsec/posture`, `POST /api/enterprise/appsec/dependencies`, `POST /api/enterprise/sandbox/analyze`, `POST /api/enterprise/security/webhook-verify`
* **Webhooks & Server Integrations:** `GET/POST /api/enterprise/integrations/webhooks`, `DELETE .../webhooks/{id}`, `POST .../webhooks/{id}/test` (SSRF-guarded); `GET/POST/DELETE /api/enterprise/integrations/servers`
* **Cloud & Compliance:** `POST /api/enterprise/cloud/posture`, `POST /api/enterprise/compliance/evaluate`, `GET /api/enterprise/compliance/export`, `GET /api/enterprise/posture/summary`
* **Attack Graph:** `POST /api/enterprise/attack-graph/paths`
* **Forensics & Hash-Chained Audit Log:** `POST /api/enterprise/forensics/verify`, `POST /api/enterprise/blockchain/anchor`, `GET /api/enterprise/blockchain/chain`, `POST /api/enterprise/blockchain/anchor/external`
* **Deception & BAS:** `POST /api/enterprise/deception/ingest`, `GET /api/enterprise/deception/events`, `GET /api/enterprise/bas/scenarios`, `POST /api/enterprise/bas/simulate`

### 3.8 Agents, Metering, Alerts & WebSockets
* `POST /api/enterprise/agents/heartbeat`, `GET /api/enterprise/agents/inventory`
* `POST/GET /api/enterprise/metering/keys`, `DELETE .../keys/{key_id}`, `POST .../keys/{key_id}/rotate`, `GET /api/enterprise/metering/usage`
* `GET /api/alerts`, `POST /api/alerts/{alert_id}/block`, `WS /ws/alerts`, `WS /ws/agent-events`

---

## 4. Complete `backend_api/` Directory & Root File Inventory

### 4.1 Root Files in `backend_api/`

| File | Purpose |
| :--- | :--- |
| `.env.example` | Environment variable template for local/Docker backend runs |
| `alembic.ini` | Alembic database migration configuration |
| `core_config.py` | Legacy/root core configuration constants |
| `docker-compose.yml` | Legacy multi-container compose file (superseded by `deploy/self-hosted/docker-compose.yml`) |
| `explanation_to_user.md` | Internal developer notes |
| `log_streamer.py` | Standalone log-streaming utility script |
| `README.md` | Backend module overview |
| `requirements.txt` | Python dependencies for `backend_api` |
| `run_manual.sh` | Manual local startup helper script |
| `__init__.py` | Python package marker |

### 4.2 All Subdirectories in `backend_api/` (Active vs. Retired/Legacy)

| Directory | Status | Role / Notes |
| :--- | :--- | :--- |
| `gateway_service/` | **Active** | Unified FastAPI entrypoint (`main.py`), `/api/enterprise/*`, 3-Layer AI (`behavioral_ml.py`, `llm_client.py`, `investigation_agent.py`), SOAR playbooks, WebSockets |
| `iam_service/` | **Active** | `/api/auth/*` JWT auth, TOTP 2FA, capability-based RBAC (`policy.py`) |
| `soar_engine/` | **Active** | `/api/soar/governed-containment/*`, approval-bound containment, auto-response policy/kill-switch, Wazuh/AWS/endpoint adapters |
| `ai_agent_orchestrator/` | **Mixed** | `triage_copilot.py` is **Active** (Layer 2 triage & NL-to-SIEM); `main.py` is **Locked/Retired** at ASGI boundary |
| `siem_ingest_service/` | **Active** | `rule_engine.py` (normalization, Sigma rules, correlation) & `clickhouse_sink.py` |
| `threat_intelligence_service/` | **Active** | `ioc_analyzer.py` (MISP/STIX2/IOC store) & OSINT API clients |
| `networking/` | **Active** | `telemetry_analyzer.py` (flows, DNS Shannon entropy, segmentation) & `tls_pcap_inspector.py` (JA3/port scans) |
| `attack_graph_engine/` | **Active** | `enterprise_path_analyzer.py` attack-path analysis |
| `cloud_security_service/` | **Active** | `posture_engine.py` cloud misconfiguration posture checks |
| `compliance_service/` | **Active** | `framework_evaluator.py` compliance framework scoring |
| `forensics_engine/` | **Active** | `custody_verifier.py` forensic artifact chain-of-custody verification |
| `honeypot_service/` | **Active** | `event_normalizer.py` deception/honeypot event normalization |
| `bas_engine/` | **Active** | `baseline_scenarios.py` Breach & Attack Simulation scenarios |
| `sandbox_service/` | **Active** | `static_analyzer.py` static artifact inspection |
| `security/` | **Active** | `appsec_posture.py` & `webhook_guard.py` (SSRF guard + HMAC signing) |
| `vulnerability_scanner_service/` | **Active** | `package_auditor.py` dependency vulnerability auditing |
| `shared/` | **Active** | SQLAlchemy ORM (`database.py`), `tenant_metering.py`, `redis_client.py`, `pqc_wrapper.py`, `zero_trust_engine.py`, `merkle.py`, settings |
| `core/` | **Active** | Standard API response envelope, exceptions, structured logging |
| `alembic/` | **Active** | 18 database schema migrations |
| `tests/` | **Active** | Backend unit/contract test modules |
| `ai_behavioral_engine/` | **Retired (Locked)** | `app.py` & `main.py` locked closed at ASGI boundary by `test_legacy_ai_behavioral_engine_boundary.py` |
| `agent_command_service/` | **Retired / Legacy** | Standalone agent command microservice (command API now in `gateway_service/agent_command_api.py`) |
| `ai/` | **Retired / Legacy** | Earlier standalone ML/UEBA/forecasting prototypes (replaced by `gateway_service/behavioral_ml.py` + `llm_client.py`) |
| `alert_storage/` | **Retired / Legacy** | Standalone alert storage service (alerts persisted in `shared/database.py` via `gateway_service`) |
| `analyzer/` | **Retired / Legacy** | Standalone analyzer stub |
| `api_gateway/` | **Retired / Legacy** | Superseded by `gateway_service/` |
| `asset_inventory/` & `asset_inventory_service/` | **Retired / Legacy** | Earlier asset inventory services |
| `audit_log_collector/` | **Retired / Legacy** | Earlier standalone audit collector (hash-chained audit blocks now in `enterprise_routes.py` + `shared/database.py`) |
| `autonomous_blue_team/` & `auto_response_engine/` | **Retired / Legacy** | Superseded by `soar_engine/` governed containment |
| `blockchain_service/` | **Retired / Legacy** | Earlier hash-chain helper (audit anchoring now in `enterprise_routes.py`) |
| `case_management_service/` | **Retired / Legacy** | Standalone case workflow service |
| `chatbot_service/` | **Retired / Legacy** | Earlier chatbot stub (replaced by Layer 2 `llm_client.py` + `triage_copilot.py`) |
| `command_dispatcher/` | **Retired / Legacy** | Standalone command dispatcher |
| `compliance_reporting_service/` | **Retired / Legacy** | Superseded by `compliance_service/` + `/api/enterprise/compliance/export` |
| `correlation_engine/` | **Retired / Legacy** | Standalone correlation consumer (active correlation in `siem_ingest_service/rule_engine.py`) |
| `dashboard_service/` | **Retired / Legacy** | Earlier dashboard backend stub |
| `dfir_toolkit/` | **Retired / Legacy** | Superseded by `forensics_engine/` & `shared/dfir_toolkit.py` |
| `endpoint_inventory_service/` | **Retired / Legacy** | Superseded by `/api/enterprise/agents/inventory` |
| `event-normalizer/`, `event_normalizer/`, `event_stream_processor/` | **Retired / Legacy** | Earlier normalizers (active normalization in `siem_ingest_service/rule_engine.py`) |
| `evidence_vault/` | **Retired / Legacy** | Superseded by `forensics_engine/` |
| `graph_intelligence_service/` | **Retired / Legacy** | Superseded by `attack_graph_engine/` |
| `lateral_movement_detector/` | **Retired / Legacy** | Earlier lateral movement detector |
| `log_normalizer/`, `log_parsers/`, `log_service/`, `log_streaming/`, `logs/` | **Retired / Legacy** | Superseded by `siem_ingest_service/` & `gateway_service/enterprise_routes.py` |
| `microsegmentation_service/` | **Retired / Legacy** | Superseded by `networking/` & `/api/enterprise/network/policies` |
| `mitre_attack_mapper/` | **Retired / Legacy** | MITRE mapping embedded in `siem_ingest_service/rule_engine.py` & `triage_copilot.py` |
| `phantomql_engine/` & `pnql_engine/` | **Retired / Legacy** | Earlier query engines (replaced by `/api/enterprise/siem/logs` + `/api/enterprise/ai/nl-query`) |
| `playbook_flow_builder/` | **Retired / Legacy** | Earlier playbook builder (active playbooks in `gateway_service/soar_playbooks.py`) |
| `plugin_marketplace/` & `plugins/` | **Retired / Legacy** | Earlier plugin registry |
| `routes/` & `schemas/` | **Retired / Legacy** | Earlier root route/schema modules (active schemas in `shared/schemas.py` & `enterprise_routes.py`) |
| `siem_integration_service/` | **Retired / Legacy** | Earlier SIEM integration stub (active SIEM in `siem_ingest_service/` + `enterprise_routes.py`) |
| `soar_playbook_engine/` | **Retired / Legacy** | Superseded by `soar_engine/` & `gateway_service/soar_playbooks.py` |
| `soc_copilot_service/` | **Retired / Legacy** | Superseded by `ai_agent_orchestrator/triage_copilot.py` & `investigation_agent.py` |
| `telemetry_ingestor/` | **Retired / Legacy** | Superseded by `/api/enterprise/siem/ship` & `shared/telemetry_ingest.py` |
| `threat_hunting_service/` | **Retired / Legacy** | Hunting routes mounted directly in `gateway_service/main.py` (`/api/threat-hunting/*`) |
| `threat_intelligence/` | **Retired / Legacy** | Superseded by `threat_intelligence_service/` |
| `vulnerability_management_service/` | **Retired / Legacy** | Superseded by `vulnerability_scanner_service/` |
