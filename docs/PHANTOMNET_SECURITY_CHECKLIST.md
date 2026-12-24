# PhantomNet Security Assessment Checklist & Threat Model

> **Honest Status:** This document is an internal security review checklist and threat model. **No external independent penetration test has been performed.**

| Domain | Current Controls | Residual Risk / Next Step |
| --- | --- | --- |
| Authentication | Bcrypt passwords, JWT auth, first-admin bootstrap locked behind `PHANTOMNET_BOOTSTRAP_TOKEN` | Add formal rotation & external auth audit |
| Authorization / RBAC | Capability checks (`alerts:read`, `cases:write`), non-self approval on decisions & recovery | Review fine-grained per-role workspace RBAC before GA |
| Tenant Isolation | All platform, multi-agent, investigation, knowledge, recovery, and dispatch queries scoped by `tenant_id` | Verify via PostgreSQL RLS as defence-in-depth in future release |
| Session Management | Token-based sessions, expiry enforcement, login redirect safety | Add automated session revocation stress tests |
| Secret Handling | `scrub_sensitive_text` & `scrub_trace_payload` redact keys/tokens; no real secrets in Git | Move dev secrets to KMS/Vault for production deployments |
| Untrusted Memory | `<untrusted_memory_data>` structural tagging; retrieved knowledge treated strictly as data | Continue adversarial prompt-injection evaluation |
| Provider Credentials | Failover pool never logs auth headers or API keys | Verify encrypted secret-at-rest storage per tenant |
| Database Access | SQLAlchemy parameterized queries, single Alembic head `a7b8c9d0e1f2`, tested PG16 backup/restore drill | Add automated scheduled backups with off-host retention |
| Audit Records | Append-only `ExecutionEventRow` with `before_update`/`before_delete` guards | Consider external tamper-evident log shipping for regulated prod |
| Dependency Risks | Clean `npm ci`, locked frontend/backend manifests | Enable continuous SCA / CVE scanning in CI before GA |
| Simulation Boundary | Zero live network scanning, blocking, or firewall ops (`enforcement_enabled=false`) | Keep simulation-only until separate safety review completes |
