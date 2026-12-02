# Opt-In Automatic Blocking Tier Design (`AUTO_RESPONSE_DESIGN.md`)

**Default:** `off` (per-tenant setting `auto_response_mode = "off"`).

## 1. Modes
- `off` (default): No automatic containment requests or executions; human-only workflow.
- `recommend`: Policy engine evaluates detections and creates `"requested"` containment proposals for human approval (`requires_approval = True`).
- `auto-execute`: Opt-in per tenant. Only bounded actions on non-critical assets may auto-execute; all others remain `"requested"` for human approval.

## 2. Allowed vs Human-Only Actions
- **May auto-execute (when `auto_response_mode == "auto-execute"`):**
  - `block_indicator` with mandatory TTL expiry (e.g., 15–60 minutes), auto-reversed on expiry unless a human confirms.
  - `isolate_endpoint` on **non-critical** assets only.
- **Always requires human approval:**
  - `terminate`, `delete`, or any action targeting **protected/critical** assets, gateways, DNS servers, or platform IPs.

## 3. Guardrails & Failure Behaviour
- **Per-tenant kill switch:** Immediately halts all automatic execution and reverts mode to `off`.
- **Protected list:** Never-block IPs/CIDRs, critical assets, platform addresses, DNS, and gateways checked at **decision time AND execution time**.
- **Thresholds & Circuit Breaker:** Minimum confidence & evidence thresholds, per-policy rate limits, per-tenant hourly caps, and a circuit breaker that disables `auto-execute` after `N` rollbacks or failures.
- **Audit & Separation of Duties:** Every automatic action writes the same HMAC-signed audit records with actor `"policy:<id>"` and justifying evidence. Policy-created requests cannot approve each other.
- **Fail-closed:** Any missing/invalid audit key, protected-list match, or adapter error aborts execution without marking success.
