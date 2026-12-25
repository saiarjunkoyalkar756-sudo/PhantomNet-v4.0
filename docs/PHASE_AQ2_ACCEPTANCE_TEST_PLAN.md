# PhantomNet Phase AQ-2 — Secret Provider Acceptance Test Plan

**Status:** Specification only — tests to be implemented in the follow-up implementation milestone.

| Test ID | Scenario | Expected Result |
| --- | --- | --- |
| AQ2-01 | `EnvSecretProvider` in `development`/`testing` | Reads env vars; allows ephemeral generation only in non-strict mode |
| AQ2-02 | `FileSecretProvider` with disposable temp secret files | Reads trimmed value from mounted file; strips trailing newline |
| AQ2-03 | Missing required secret in `production` | Startup fails closed with secret-free error message |
| AQ2-04 | Missing `NEO4J_PASSWORD` when `PHANTOMNET_GRAPH_BACKEND=postgres` | Startup succeeds cleanly (conditional validation) |
| AQ2-05 | Missing `NEO4J_PASSWORD` when `PHANTOMNET_GRAPH_BACKEND=neo4j` in `production` | Startup fails closed |
| AQ2-06 | Insecure default value (`changeme`) in `production` | Rejected at startup |
| AQ2-07 | Provider initialization failure / outage in `production` | Fails closed without printing credentials or connection strings |
| AQ2-08 | Secret redaction across logs, traces, errors, and diagnostics | Zero raw secret values emitted |
| AQ2-09 | Metadata version change simulation | Provider reports updated version label without leaking secret text |
| AQ2-10 | Existing consumer regression (`gateway_service/main.py`, `iam_service/auth_methods.py`, `service_factory.py`) | All existing tests pass |

**Constraint:** Use only disposable synthetic test strings and temp files — never real credentials or external KMS/Vault endpoints.
