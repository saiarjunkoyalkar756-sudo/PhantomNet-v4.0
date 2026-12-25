# PhantomNet V2.2 — Integration Gap Report

1. **V2.1 `unified_pipeline.py` not yet exposed on an HTTP upload/replay endpoint:** Works directly in Python/tests; `POST /replay` still uses `log_replay.py` without routing all 4 formats through `ingest_unified_offline_lines()`.
2. **V1.5 orchestration & memory endpoints have no dedicated UI panel yet:** `GET /v06/orchestration` and `GET /v06/reports/{report_id}/memory` are implemented and API-tested, but not yet surfaced in `OverviewPage` / `UnifiedInvestigationHub`.
3. **Overview vs. Evidence Explorer counts:** Confirmed historically inconsistent on earlier EC2 deployment; local V0.4–V2.1 commits have not been re-verified against live Postgres on EC2.
4. **Local vs. deployed drift:** Over 25 local commits (`0529793`..`5bdcdc9`) are not deployed to `13.201.229.229`.
5. **Dual test-suite split:** Windows runs `33` focused V0.4–V2.1 tests cleanly; `3` Linux/Docker test files cannot even be collected on Windows (`fcntl`, `docker.errors`).
