# PhantomNet V1.1 — Test Results

| Check | Command | Exit Code | Result |
|---|---|---|---|
| Backend pytest (13 files) | `pytest tests/test_v09_acceptance.py ... tests/test_pfirewall_replay.py -q` | `0` | `27 passed, 15 warnings in 29.05s` |
| Frontend ESLint | `npm run lint` | `0` | `0` errors, `0` warnings |
| Frontend Vitest (incl. `investigationContext.test.js` & deep-link tests) | `npx vitest run --testTimeout=15000` | `0` | `23/23` files, `69/69` tests in `15.66s` |
| Frontend Vite production build | `npm run build` | `0` | `✓ built in 10.62s` (`3443` modules) |

## Defect Caught & Fixed During Validation
- `V06DecisionQualityPanel.jsx` and `UnifiedInvestigationHub.jsx` originally listed URL params in `load()`'s `useCallback` dependencies, causing redundant API refetches on report dropdown switches. Fixed using `urlCtxRef` inside `load()` plus a separate selection-sync `useEffect` — zero redundant fetches.
