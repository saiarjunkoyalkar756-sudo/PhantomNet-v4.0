# PhantomNet V0.8 — Test Report

| Check | Command | Exit Code | Result |
|---|---|---|---|
| Backend regression (11 files: V0.7, V0.6, V0.5, V0.4.2, V0.4.1, Stages 2–5, governance) | `pytest tests/test_v07_trust_reliability.py ... tests/test_governance_invariants.py -q` | `0` | `25 passed, 14 warnings in 25.72s` |
| Frontend ESLint | `npm run lint` | `0` | `0` errors, `0` warnings |
| Frontend Vitest (incl. new `UnifiedInvestigationHub.test.jsx`) | `npx vitest run --testTimeout=15000` | `0` | `21/21` files, `62/62` tests in `17.10s` |
| Frontend Vite production build | `npm run build` | `0` | `✓ built in 11.08s` (`3441` modules) |

- Warnings: 14 `pytest_asyncio` loop deprecation warnings + 1 dev-secret warning (pre-existing).
- Zero live adapters/transports called.
