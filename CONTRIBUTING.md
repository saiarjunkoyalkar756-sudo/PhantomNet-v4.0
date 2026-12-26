# Contributing to PhantomNet

Thank you for contributing to PhantomNet. Every change should keep the platform inspectable, fail-closed, and safe to operate.

## Contribution Ladder

1. **Docs & Good First Issues:** Fix documentation links, clarify setup steps, or add small tests.
2. **Reviewed Code:** Implement scoped bug fixes, parsers, detection rules, or UI improvements with tests.
3. **Module Owner:** Maintain a specific area (e.g., `traffic_intel`, `runtime`, `dashboard_frontend`, `deploy/community`) after consistent reviewed contributions.

## Development Workflow

1. Fork the repository and create a branch from `main`.
2. Keep changes focused and preserve existing authentication, RBAC, tenant isolation, and audit guarantees.
3. Update `CHANGELOG.md` under `[Unreleased]` for user-visible changes.
4. Run the relevant checks below before opening a pull request.

## Local Checks

### Backend

```bash
python3 -m pytest -q -p no:cacheprovider tests/test_v23_core_integration.py tests/test_v15_orchestration.py
python3 scripts/evaluate_v07_independent.py
```

### Frontend

```bash
cd dashboard_frontend
npm ci
npm run lint
npx vitest run --testTimeout=15000
npm run build
```

## Security Invariants (Review Law)

Pull requests violating any of these invariants will be rejected:

1. **No approval bypass:** No code path may bypass human approval gates for `block`, `isolate`, or `terminate` actions.
2. **No silent failure-to-success:** No adapter failure or missing prerequisite may be silently converted into a containment success.
3. **No hardcoded or logged secrets:** Never commit `.env` files, API keys, tokens, HMAC keys, or credentials, and never emit secret values in logs.
4. **Tests required for governance changes:** Any modification to response-governance, approval, or HMAC audit-chain modules must include automated tests in the same PR.

## Database & Audit Rules

- Use `UUIDString` (`VARCHAR(36)`) for `tenant_id` foreign keys referencing `tenants.id`.
- Keep `execution_events` and response audit chains strictly append-only.
- Follow the expand-contract migration pattern so upgrades remain backward-compatible for at least one version.

## Reporting Security Issues

Do **not** open public GitHub issues for vulnerabilities. Follow [SECURITY.md](SECURITY.md).
