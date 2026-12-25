# PhantomNet V0.9 — Reliability Review

- **Stale request & unmount protection:** `mountedRef` + `reqSeqRef` prevent outdated async responses from overwriting newer UI state or updating unmounted components.
- **Duplicate execution guard:** `handleRun` short-circuits when `running === true` and disables the button while in flight.
- **Pagination parity & validation:** Both `GET /v05/reports` and `GET /v06/reports` enforce `limit` (`1..100`) and `offset` (`>= 0`, `422` on negative values).
- **Restart persistence & tenant isolation:** Verified via file-backed SQLite engine disposal/recreation in `tests/test_v09_acceptance.py` and `tests/test_v07_trust_reliability.py`.
- **Partial agent failure:** Isolated cleanly; remaining agents complete and the report records `outcome="disputed"` with `partial_agent_failure`.
