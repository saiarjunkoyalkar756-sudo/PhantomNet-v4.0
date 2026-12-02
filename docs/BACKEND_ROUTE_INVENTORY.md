# Backend Route Inventory

## Needs Attention (No Auth or Client-Supplied Tenant)
| Method | Path | Auth Dependency | Capability / Role | Tenant Scoping | Changes State | Location |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/alerts/blacklisted` | None | None | None | Yes (`BlacklistedIP`) | `backend_api/routes/alerts.py:53` |
| `GET` | `/alerts` | None | None | None | No | `backend_api/correlation_engine/app.py` |

## Authenticated / Governed Routes (Key Gateway & SOAR Endpoints)
| Method | Path | Auth Dependency | Capability / Role | Tenant Scoping | Changes State | Location |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/alerts` | `require_capability("alerts:read")` | `alerts:read` | Token (`current_user.tenant_id`) | No | `backend_api/gateway_service/main.py:673` |
| `POST` | `/api/alerts/{alert_id}/block` | `require_capability("response:request")` | `response:request` | Token (`current_user.tenant_id`) | Yes (creates governed containment request) | `backend_api/gateway_service/main.py:786` |
| `GET` | `/api/threat-hunting/dashboard/summary` | `require_capability("alerts:read")` | `alerts:read` | Token (`current_user.tenant_id`) | No | `backend_api/gateway_service/main.py:552` |
| `WS` | `/ws/alerts` | First-message JWT (`jwt.decode`) | Valid JWT + `tenant_id` | Token (`payload["tenant_id"]`) | No | `backend_api/gateway_service/main.py:740` |
| `GET` | `/api/soar/governed-containment/requests` | `require_capability("alerts:read")` | `alerts:read` | Token (`current_user.tenant_id`) | No | `backend_api/soar_engine/governed_api.py:604` |
| `POST` | `/api/soar/governed-containment/requests` | `require_capability("response:request")` | `response:request` | Token (`current_user.tenant_id`) | Yes | `backend_api/soar_engine/governed_api.py:474` |
| `POST` | `/api/soar/governed-containment/requests/{id}/decision` | `require_capability("response:approve")` | `response:approve` | Token (`current_user.tenant_id`) | Yes | `backend_api/soar_engine/governed_api.py:505` |
| `POST` | `/api/soar/governed-containment/requests/{id}/execute` | `require_capability("response:approve")` | `response:approve` | Token (`current_user.tenant_id`) | Yes | `backend_api/soar_engine/governed_api.py:535` |
| `POST` | `/api/soar/governed-containment/requests/{id}/rollback` | `require_capability("response:approve")` | `response:approve` | Token (`current_user.tenant_id`) | Yes | `backend_api/soar_engine/governed_api.py:550` |
| `GET` | `/api/soar/governed-containment/audit/verify` | `require_capability("audit:read")` | `audit:read` | Token (`current_user.tenant_id`) | No | `backend_api/soar_engine/governed_api.py:577` |

## Enforcement Paths
| Component / Route | Auth | Tenant Check | Approval Check | Audit Record | Reachable via Gateway | Location |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `POST /api/alerts/{alert_id}/block` | `require_capability("response:request")` | Token (`current_user.tenant_id`) | Creates `"requested"` containment | Yes (`containment.requested`) | Yes | `backend_api/gateway_service/main.py:786` |
| `POST /alerts/blacklisted` | None | None | None | No | Mounted via `routes/alerts.py` | `backend_api/routes/alerts.py:53` |
| `soar_engine/app.py` | Retired (`410`) | N/A | N/A | N/A | No | `backend_api/soar_engine/app.py:40` |
| `auto_response_engine/main.py` | Retired (`410`) | N/A | N/A | N/A | No | `backend_api/auto_response_engine/main.py:28` |
| `microsegmentation_service/main.py` | Retired (`410`) | N/A | N/A | N/A | No | `backend_api/microsegmentation_service/main.py:25` |
| `honeypot_service/main.py` | Retired (`410`) | N/A | N/A | N/A | No | `backend_api/honeypot_service/main.py:30` |
| `gateway_service/agent_api.py` | Retired (`410`) | N/A | N/A | N/A | No | `backend_api/gateway_service/agent_api.py:19` |
