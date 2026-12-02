# Frontend API Contract Check

Read-only audit comparing fields read by `dashboard_frontend` against `backend_api/` routes.

| UI Page | Endpoint | Fields Read | Exists in Backend | File & Line |
| :--- | :--- | :--- | :--- | :--- |
| `Dashboard.jsx` | `GET /threat-hunting/dashboard/summary` | `total_alerts`, `severity_counts` (`critical`, `high`, `medium`, `low`, `info`), `recent_activity` / `recent_alerts` | Yes | `backend_api/gateway_service/main.py:552` & `backend_api/threat_hunting_service/main.py:111` |
| `Dashboard.jsx` | `GET /threat-hunting/dashboard/summary` | `mean_response_time`, `volume_trend`, `weekly_heatmap`, `platform_health`, `mitre_coverage` | Yes (`mean_response_time` is `null` when unavailable) | `backend_api/gateway_service/main.py:552` |
| `Dashboard.jsx` | Socket.IO `/socket.io` (`alert` event) | `alert` event payload (`id`, `alert_name`, `severity`, `source_ip`) | No (`python-socketio` not installed in backend; UI falls back to 30s polling) | `dashboard_frontend/src/pages/Dashboard.jsx:62` |
| `AlertsPage.jsx` | `GET /api/alerts` | `id`, `alert_name`, `severity`, `timestamp`, `event_data`, `tenant_id`, `status`, `decision_trace` | Yes (`decision_trace` is `null` if not stored in `event_data`) | `backend_api/gateway_service/main.py:666` |
| `AlertsPage.jsx` | `POST /api/alerts/{alert_id}/block` | `alert_id`, `target`, `request_id`, `status` (`"requested"`) | Yes (creates governed containment request) | `backend_api/gateway_service/main.py:786` |
| `SOARPage.jsx` | `GET /api/soar/governed-containment/requests` | `request_id`, `action`, `target`, `status`, `created_at`, `approved_at`, `approved_by`, `executed_at` | Yes (core request fields) | `backend_api/soar_engine/governed_api.py` |
| `SOARPage.jsx` | `GET /api/soar/governed-containment/requests` | `audit_signature` / `audit_signed`, `verified_at` / `verification_status`, `can_rollback` / `rollback_ready` | Unsure / Optional (`LifecycleStepper` renders `unknown` when absent) | `dashboard_frontend/src/features/governed-response/LifecycleStepper.jsx:20` |
| `SOARPage.jsx` | `GET /api/soar/governed-containment/audit/verify` | `valid` / `intact`, `record_count` | Yes | `backend_api/soar_engine/governed_api.py:577` |

## `?alert_id=` Mapping on `/soar`
- In `SOARPage.jsx`, `?alert_id=` currently prefills `target` (`Scoped target`) in `createContainmentRequest({ action, target, ... })` because `createContainmentRequest` has no dedicated `alert_id` field in the form. If the backend adds an `alert_id` field to `createContainmentRequest`, `?alert_id=` can also be passed there.

## Backend Tasks (Missing / Optional Fields)
1. Add `mean_response_time`, `volume_trend`, `weekly_heatmap`, `platform_health`, and `mitre_coverage` to `GET /api/threat-hunting/dashboard/summary` if desired.
2. Add `tenant_id`, `status`, and `decision_trace` to `GET /api/alerts` response items.
3. Confirm or expose `audit_signed`, `verification_status`, and `rollback_ready` on containment request objects.
4. Wire Socket.IO `alert` event emission in `gateway_service` (or document the WebSocket URL) so `Dashboard.jsx` transitions from `Reconnecting (polling)` to `Live feed`.
