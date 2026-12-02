# PhantomNet v4.0 Service Map

## Services
| Service | Port | Dependencies | Health Route | Status | Frontend Callers |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `gateway-service` | `8000` (VPS `8011`) | `postgres`, `redpanda`, `redis`, `neo4j` | `/health`, `/ready`, `/metrics` | **LIVE** | `Dashboard.jsx`, `AlertsPage.jsx`, `Login.jsx`, `SOARPage.jsx` |
| `threat_hunting_service` | `8000` (via gateway) | `postgres` | `/health` | **LIVE** | `threatHunting.service.js`, `ThreatHuntingPage.jsx` |
| `soar_engine` (`governed_api.py`) | Mounted at `/api/soar` | `postgres` | via gateway | **LIVE** | `governedResponse.service.js`, `SOARPage.jsx` |
| `iam_service` | Mounted in gateway | `postgres`, `redis` | via gateway | **LIVE** | `authStore.js`, `Login.jsx` |
| `telemetry_ingestor` | `8000` | `redpanda` | `/health` | **LIVE** (compose) | Agent / forwarder |
| `event_normalizer` | `8002` | `redpanda` | `/health` | **LIVE** (compose) | Internal bus |
| `alert_storage` | `8004` | `redpanda`, `postgres` | `/health` | **LIVE** (compose) | Internal bus |
| `correlation_engine` | `8000` | `redpanda`, `postgres` | `/health` | **LIVE** (legacy) | None in dashboard |
| `case_management_service`, `compliance_service`, `compliance_reporting_service`, `dfir_toolkit`, `forensics_engine`, `graph_intelligence_service`, `microsegmentation_service`, `siem_integration_service`, `vulnerability_scanner_service`, `vulnerability_management_service`, `sandbox_service`, `auto_response_engine`, `ai_behavioral_engine`, `attack_graph_engine`, `bas_engine`, `honeypot_service`, `soar_engine/app.py` | N/A | N/A | `410 Gone` | **RETIRED** (by design) | Legacy pages (`CaseManagementPage`, `ForensicsPage`, etc.) |

## End-to-End Data Path (As Coded)
1. **Event ingest:** `backend_api/telemetry_ingestor/` (or inline WAF in `backend_api/gateway_service/main.py:406`).
2. **Normalise:** `backend_api/event_normalizer/`.
3. **Correlate:** `backend_api/correlation_engine/app.py`.
4. **Alert persist:** `backend_api/gateway_service/main.py:377` (`_record_alert`) -> PostgreSQL `alerts` + `broadcast_tenant_alert` (`/ws/alerts`).
5. **Dashboard summary:** `backend_api/gateway_service/main.py:552` (`GET /api/threat-hunting/dashboard/summary`).
6. **Containment request:** `backend_api/soar_engine/governed_api.py:474` (`POST /api/soar/governed-containment/requests`) -> `GovernedContainmentService.create_request`.
7. **Approval:** `backend_api/soar_engine/governed_api.py:505` -> `GovernedContainmentService.approve` (separation of duties enforced).
8. **Adapter execution:** `backend_api/soar_engine/governed_containment.py:328` (`execute`, dry-run/disabled by default).
9. **Verification & Rollback:** `backend_api/soar_engine/governed_containment.py` (`rollback`, `verify_audit_chain`).
