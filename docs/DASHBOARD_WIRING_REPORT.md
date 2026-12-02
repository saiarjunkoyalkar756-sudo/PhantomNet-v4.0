# Dashboard Wiring Report

| Route | Sidebar Label | Endpoint(s) | Status | User Sees Today |
| :--- | :--- | :--- | :--- | :--- |
| `/dashboard` | Command center | `GET /api/threat-hunting/dashboard/summary`, `GET /api/soar/governed-containment/requests`, `WS /ws/alerts` | `200` | Live KPIs, trend, severity mix, heatmap, health, MITRE coverage, activity feed |
| `/alerts` | Alerts | `GET /api/alerts`, `POST /api/alerts/{id}/block` | `200` | Paginated/sortable alerts table, detail drawer, governed containment request |
| `/soar` | Governed response | `GET/POST /api/soar/governed-containment/requests`, `GET /audit/verify` | `200` (fallback `[]` when `phantomnet_core` absent in gateway) | Containment form, lifecycle stepper, fail-closed gate, audit chain panel |
| `/threat-hunting` | Threat hunting | `GET /threat-hunting/dashboard/summary` | `200` | Live hunt summary |
| `/case-management`, `/threat-graph`, `/siem-integration`, `/forensics`, `/attack-graph`, `/vulnerabilities`, `/sandbox`, `/self-healing` | Various | Retired `410 Gone` services | `410` | `RetiredFeature` / error state |
