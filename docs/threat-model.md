# PhantomNet Threat Model

> **Scope honesty:** The security posture of a single-host self-hosted lab deployment differs from a multi-tenant production deployment. All response adapters (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, `telemetry_replication`) remain disabled by default.

## 1. Asset Inventory

| Asset | Sensitivity | Storage / Boundary |
|---|---|---|
| Runtime secrets (`POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `JWT_SECRET_KEY`, HMAC keys, LLM API keys) | Critical | Environment / `0600` `.env` file (never committed or logged) |
| Signed response audit chain | Critical | Append-only HMAC-SHA256 chained records |
| Canonical security events & raw log excerpts | High | Tenant-scoped database tables; HMAC-pseudonymized account tokens |
| Investigation reports, analyst notes & lifecycle history | High | Tenant-scoped append-only records |
| Admin bootstrap claim token | Critical (one-time) | Printed once by `install.sh`; cleared after initial admin setup |

## 2. Five-Band Architecture & Trust Boundaries

```text
[Band 1: Untrusted Sources]
  Raw SSH/firewall/Zeek/HTTP logs, synthetic replay, endpoint telemetry
         │  (Trust Boundary A: untrusted input, prompt-injection surface)
         ▼
[Band 2: Ingestion & Normalization]
  unified_pipeline.py, schema validation, SHA-256 dedupe, HMAC pseudonymization
         │  (Trust Boundary B: tenant isolation & capability checks)
         ▼
[Band 3: Core Intelligence & Governance]
  Detection rules, 9-agent decision quality, QA challenge, lifecycle state machine
         │  (Trust Boundary C: human approval + HMAC audit chain)
         ▼
[Band 4: Response Execution (disabled by default)]
  Fail-closed adapters, verification receipts, rollback
         │  (Trust Boundary D: authentication, RBAC, CORS, loopback bind)
         ▼
[Band 5: Operator Interface]
  React/Vite SOC dashboard, API gateway
```

## 3. STRIDE Pass by Band

| Band | Primary Threats | Key Mitigations in Repository | Verification / Tests |
|---|---|---|---|
| **1. Sources** | Prompt injection in log fields; malformed/forged timestamps; spoofed source metadata | Treat log fields as untrusted data; safe timestamp parsing (`_safe_parse_ts`); explicit `malformed_timestamp_event_ids` | `tests/test_v07_trust_reliability.py`, `tests/test_v21_unified_pipeline.py` |
| **2. Ingestion** | Duplicate replay floods; cross-tenant data mixing; PII/account leakage | Deterministic SHA-256 deduplication; HMAC-SHA256 `account_token`; strict `tenant_id` scoping | `tests/test_v21_unified_pipeline.py`, `tests/test_v23_core_integration.py` |
| **3. Core** | Fabricated evidence citations; self-approval; LLM overriding deterministic rules | Direct `_audit_evidence_references()`; `can_self_approve=false`; deterministic rules decide detection; append-only lifecycle transitions | `tests/test_v06_decision_quality.py`, `tests/test_v13_lifecycle_governance.py`, `tests/test_v15_orchestration.py` |
| **4. Response** | Bypassing approval gate; silent adapter failure converted to success; tampered audit rows | Fail-closed containment; HMAC-chained audit verification; all four live adapters disabled by default | `scripts/run_wazuh_governed_response_dry_run.py`, governance regression tests |
| **5. Operator** | Unauthenticated access; exposed DB/API ports; stale secrets | Loopback-only bindings in `deploy/community/docker-compose.yml`; internal DB network; `no-new-privileges:true`; `0600` `.env` | `deploy/community/docker-compose.yml`, `tests/test_self_hosted_release_preflight.py` |

## 4. Adversary Classes Considered

1. **Tenant-hostile authenticated analyst:** Attempts to read another tenant's reports, notes, copilot decisions, or historical memory. Mitigated by tenant-scoped queries across all guarded routes.
2. **Untrusted log / prompt-injection attacker:** Embeds instructions or malformed payloads in raw SSH/HTTP/DNS fields. Mitigated by deterministic rule detection and explicit citation verification.
3. **Supply-chain / release tampering attacker:** Targets container images or release artifacts. Target mitigations in `.github/workflows/release.yml` (CycloneDX SBOM, `SHA256SUMS`, build-provenance attestation, anonymous pull check).
4. **Local compose network intruder:** Attempts direct database access. Mitigated by keeping `postgres` and `redis` on the internal bridge network with no published host ports.

## 5. Known Limitations (Honest Gaps)

- Secrets-at-rest AES-256-GCM encryption for all stored integration credentials is targeted for P3/P4 (Blueprint §9.1).
- Single-host community compose is designed for lab/small-team evaluation, not high-availability multi-region production.
- Independent third-party penetration testing has not yet been performed.
