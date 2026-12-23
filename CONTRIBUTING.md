# Contributing to PhantomNet

Thank you for contributing to PhantomNet!

## Workflow
1. Fork the repository and create a feature branch from `main`.
2. Keep changes focused and preserve existing authentication, RBAC, tenant isolation, and audit guarantees.
3. Run verification checks before opening a pull request.

## Local Checks

### Backend
```bash
python -m pytest -v tests/test_platform_api.py tests/test_postgres_agent_platform_schema.py tests/test_autonomous_defense_migration.py tests/test_dashboard_soc_console_contract.py
```

### Frontend
```bash
cd dashboard_frontend
npm ci
npm run lint
npm test
npm run build
```

## Security & Boundaries
- Never commit `.env` files, API keys, tokens, or credentials.
- Use `UUIDString` (`VARCHAR(36)`) for `tenant_id` foreign keys referencing `tenants.id`.
- Keep `execution_events` strictly append-only.
- Report security issues privately as described in [SECURITY.md](SECURITY.md).
