# PhantomNet V2.0 — Governed Response Architecture

All protective response remains **disabled by design** (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`).

## Governed Flow (Verified in Simulation)
`Proposal (target, action, reason, expiry, rollback)` → `QA Content Check` → `Human Approval Gate (no self-approval, no reused/mismatched approval)` → `Simulate` → `Verify` → `Rollback` → `HMAC-Signed Audit Chain + Pinned Checkpoint (tail-truncation detected)`

## Live Adapters (Disabled & Spied in Tests)
1. `endpoint_containment` — DISABLED
2. `aws_security_group_containment` — DISABLED
3. `wazuh_active_response` — DISABLED
4. `telemetry_replication` — DISABLED

Enabling any single reversible action (e.g., temporary IP block with allowlist, expiry, rollback, and kill switch) requires an isolated lab environment and explicit written owner approval (Stage 6).
