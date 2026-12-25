# PhantomNet V1.0 RC — Auth, Authorization & Tenant Boundary Review

- **Route guard audit (`backend_api/gateway_service/traffic_intel_routes.py`):** All **31 / 31** routes explicitly enforce either `require_capability("alerts:read")` or `require_capability("cases:write")`. Zero unguarded routes found.
- **Tenant scoping:** All V0.5 and V0.6 persistence/retrieval queries filter explicitly by `GraphNodeRow.tenant_id == tenant_id`. Cross-tenant `GET /reports/{report_id}` returns `404`; cross-tenant `GET /reports` returns `total: 0`.
- **Governance invariants:** Self-approval blocked (`can_self_approve=false`), missing/rejected approvals block simulated execution, and all 4 live adapters/transports remain disabled and verified uncalled via spies in `tests/test_governance_invariants.py`, `test_v06_decision_quality.py`, `test_v07_trust_reliability.py`, and `test_v09_acceptance.py`.
