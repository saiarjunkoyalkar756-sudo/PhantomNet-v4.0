# Autonomous Defence Readiness & Governance Assessment

- **Status:** Simulation-only, fail-closed governance verified. **Live enforcement: NO-GO.**

## Live Containment Adapter Audit (Verified in Source)
| Adapter / Transport | File | Default Env Flag | Default State |
|---|---|---|---|
| Endpoint Containment | `backend_api/soar_engine/endpoint_containment_adapter.py` | `PHANTOMNET_ENDPOINT_CONTAINMENT_ENABLED` | `"false"` (disabled) |
| AWS Security Group | `backend_api/soar_engine/aws_security_group_adapter.py` | `PHANTOMNET_AWS_SECURITY_GROUP_CONTAINMENT_ENABLED` | `"false"` (disabled) |
| Wazuh Active Response | `backend_api/soar_engine/wazuh_active_response_adapter.py` | `PHANTOMNET_WAZUH_RESPONSE_ENABLED` | `"false"` (disabled) |
| Telemetry Replication | `backend_api/correlation_engine/telemetry_replication.py` | `PHANTOMNET_TELEMETRY_REPLICATION_ENABLED` | `"false"` (`DisabledTelemetryReplicationTransport`) |

## Governance & Fail-Closed Controls Verified
- `enforcement_enabled = false`, `enforcement_executed = false`, `is_simulated = true`, `can_self_approve = false`.
- Contradictory findings, fabricated/incorrect evidence references, and unsupported compromise assumptions are marked `disputed` / `rejected` in `evaluate_v07_independent.py` (`14/14` passed).
- High-severity / low-confidence findings (`v07-s11`) remain transparently separated rather than collapsed into high-confidence compromise claims.
- Observed vs. inferred edges remain distinct in `evaluate_v05_suite.py` (`23` observed edges, `7` inferred edges).
- All 4 CI/review security invariants are encoded in `CONTRIBUTING.md` and checked by `scripts/check_security_invariants.py` (exit `0`).

## Defence Readiness Matrix
| Capability | Status | Missing Control for Future Lab Pilot |
|---|---|---|
| Human approval gate | Implemented (offline/dry-run) | Production MFA/OIDC reviewer identity assurance |
| HMAC-signed audit chain | Implemented (offline/dry-run) | External immutable audit checkpoint / WORM export |
| Live containment adapters | Disabled by default | Explicit written lab authorization + live rollback drill |
| AI autonomy | Advisory only | Must never gain direct adapter execution authority |
