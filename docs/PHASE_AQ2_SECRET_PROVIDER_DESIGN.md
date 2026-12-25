# PhantomNet Phase AQ-2 — Secret Provider Design

**Status:** Design & specification only — **NOT implemented in runtime code yet**.
**Baseline:** `feat/platform-v0.2-polish` at `b3ceb32aa18043528227ce418a7a08f722e31cc8`

## 1. Existing Implementation
- `backend_api/shared/secret_manager.py` reads solely from `os.getenv`, generates ephemeral hex secrets in `development`/`testing`, and fails closed in `production`/`staging`.
- `backend_api/shared/service_factory.py:40` calls `validate_secrets()` on service startup.
- **Confirmed gap:** `CRITICAL_SECRET_KEYS` unconditionally requires `NEO4J_PASSWORD` in `production`/`staging` even when `PHANTOMNET_GRAPH_BACKEND=postgres` (whereas `gateway_service/main.py:73` already loads `NEO4J_PASSWORD` lazily).

## 2. Target Provider-Neutral Contract (`SecretProvider`)
```text
SecretProvider (Protocol)
├── EnvSecretProvider      # default for dev/test/single-node Compose
├── FileSecretProvider     # Docker/K8s mounted secret files (e.g. /run/secrets/*)
└── ExternalSecretAdapter  # lazy interface for Vault / AWS Secrets Manager / GCP SM
```
- **Selection:** `PHANTOMNET_SECRET_PROVIDER=env|file|vault|aws_sm|gcp_sm` (defaults to `env`).
- **Methods:** `get(name) -> str | None`, `metadata(name) -> {present, version, source}`, `health() -> bool`.
- **Conditional validation:** Build required key set dynamically from enabled features:
  - Always required in `production`/`staging`: `JWT_SECRET_KEY` (>=32 chars), `DB_PASSWORD` (>=8 chars).
  - Conditionally required: `NEO4J_PASSWORD` only when `PHANTOMNET_GRAPH_BACKEND=neo4j`; `PHANTOMNET_BOOTSTRAP_TOKEN` only during initial first-admin bootstrap.
  - Known insecure defaults (`changeme`, etc.) remain rejected in strict environments.
- **Rotation & revocation:** Expose metadata `version` without assuming every provider supports push rotation; JWT rotation should support a grace-period secondary verification key (`JWT_SECRET_KEY_PREVIOUS`, optional).
- **Security rules:** Never log secret values, never return secret values in API/UI/diagnostics, fail closed on provider outage in `production`/`staging`, least-privilege read-only IAM policies per service.

## 3. Unresolved Decisions (Owner Sign-Off Required)
1. Primary external secret backend target (`HashiCorp Vault` vs `AWS Secrets Manager` vs `GCP Secret Manager`).
2. Whether `FileSecretProvider` should watch for file updates or require rolling restarts on rotation.
3. Exact JWT key-rotation overlap window.
