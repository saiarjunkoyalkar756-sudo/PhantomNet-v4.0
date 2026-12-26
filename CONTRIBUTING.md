# Contributing to PhantomNet

Thank you for contributing to PhantomNet. Every change must preserve our defensive posture, inspectability, and fail-closed security invariants.

## 15-Minute Local Setup

```bash
git clone https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0.git
cd PhantomNet-v4.0

# Backend isolated environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Verify invariants & synthetic eval
python3 scripts/check_security_invariants.py
python3 scripts/evaluate_v07_independent.py

# Frontend SOC dashboard
cd dashboard_frontend
npm ci && npm run lint && npx vitest run --testTimeout=15000 && npm run build
```

## Contribution Ladder & Labels

- **`good-first-issue`:** Documentation fixes, small unit tests, accessibility tweaks, CLI UX polish (see [docs/ISSUE_SEEDS.md](docs/ISSUE_SEEDS.md)).
- **`help-wanted`:** Scoped feature work, parser coverage, compose healthcheck hardening.
- **Module Owner:** Consistent reviewed contributors owning a directory listed in `.github/CODEOWNERS`.

## PR Checklist Mapped to CI Gates

| PR Check | Matching CI / Local Command |
|---|---|
| Security & Blueprint invariants | `python3 scripts/check_security_invariants.py` |
| Backend tests | `python3 -m pytest -q -p no:cacheprovider` |
| Dashboard lint + tests + build | `cd dashboard_frontend && npm run lint && npx vitest run --testTimeout=15000 && npm run build` |
| Shell syntax & dry-runs | `bash -n install.sh update.sh backup.sh phantomnet-cli` |
| Compose config validity | `docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env.example config -q` |
| Changelog updated | Add entry under `## [Unreleased]` in `CHANGELOG.md` |

## Security-Sensitive Change Protocol

Pull requests touching response governance, approval gates, HMAC audit chains, tenant scoping, auth, or secrets handling:
1. Must include dedicated automated regression tests proving **fail-closed** behavior in the same PR.
2. Must explicitly note security impact and rollback steps in the PR description.
3. Require maintainer review before merge.

## Four Non-Negotiable Security Invariants (Review Law)

1. **No approval bypass:** No code path may bypass human approval gates for `block`, `isolate`, or `terminate`.
2. **No silent failure-to-success:** No adapter failure may be converted into a containment success.
3. **No hardcoded or logged secrets:** Never commit `.env` files, keys, tokens, or credentials, and never emit them in logs or CLI output.
4. **Tests required for governance changes:** Changes to response-governance or audit-chain modules must ship with automated tests.

## Database & Audit Rules
- Use `UUIDString` (`VARCHAR(36)`) for `tenant_id` foreign keys referencing `tenants.id`.
- Keep `execution_events` and response audit chains strictly append-only.
- Report vulnerabilities privately per [SECURITY.md](SECURITY.md).
