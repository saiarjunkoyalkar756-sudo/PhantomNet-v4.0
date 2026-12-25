# PhantomNet V0.9 — Test Report

| Check | Command | Exit Code | Result |
|---|---|---|---|
| Backend pytest (12 files: V0.9, V0.7, V0.6, V0.5, V0.4.2, V0.4.1, Stages 2–5, governance) | `pytest tests/test_v09_acceptance.py ... tests/test_governance_invariants.py -q` | `0` | `26 passed, 15 warnings in 26.42s` |
| Independent offline synthetic eval | `python scripts/evaluate_v07_independent.py` | `0` | `14/14` passed, `TP=6, FP=0, TN=8, FN=0` (`synthetic_only: true`) |
| Frontend ESLint | `npm run lint` | `0` | `0` errors, `0` warnings |
| Frontend Vitest | `npx vitest run --testTimeout=15000` | `0` | `21/21` files, `63/63` tests in `16.86s` |
| Frontend Vite production build | `npm run build` | `0` | `✓ built in 13.39s` (`3441` modules) |

Warnings are pre-existing (`pytest_asyncio` event-loop deprecations + 1 dev-secret warning). Zero live adapters/transports called.
