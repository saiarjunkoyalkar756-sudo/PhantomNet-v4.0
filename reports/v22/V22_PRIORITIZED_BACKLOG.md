# PhantomNet V2.2 — Prioritized Engineering Backlog

## P0 — Fundamental Product Blockers (do first)
1. **Linux CI + full Postgres test verification**
   - *Current:* Windows SQLite green; 7 Linux-only failures + 3 uncollectable files.
   - *Missing:* Green Linux CI run against real Postgres & Redis.
   - *Why it matters:* Proves the product actually works on its target Ubuntu server runtime.
2. **Owner-approved EC2 deployment & live browser acceptance**
   - *Current:* `0529793`..`5bdcdc9` local only.
   - *Missing:* Deployed V2.x stack on `13.201.229.229` verified in browser.
   - *Why it matters:* Eliminates local-vs-deployed drift.

## P1 — Core Product Integration
3. **Wire `unified_pipeline.py` into `POST /replay` + add UI replay upload**
   - *Dependencies:* None. *Acceptance:* Uploading raw SSH/`pfirewall`/Zeek/web text produces deduplicated events and a V0.6/V0.7 report.
4. **Surface V1.5 `/orchestration` queue & `/memory` matches in UI**
   - *Dependencies:* Existing APIs (`ff1bf58`). *Acceptance:* Analysts see P1–P4 ranked queue and `historical_only` memory matches in `/investigations`.
5. **Real-LLM vs. deterministic 9-agent benchmark**
   - *Dependencies:* API key supplied by owner. *Acceptance:* Documented cost, latency, QA rejection rate, and unsupported-claim rate using sanitized offline logs (no mocks).

## P2 — Intelligence Quality & Reliability
6. **Sanitized real-log validation set**
   - *Missing:* Non-synthetic benign noise + real incident exports with frozen SHA-256 checksums.
   - *Why it matters:* Measures actual FPR and rule gaps instead of synthetic `n=14` scores.
7. **Dedicated Postgres schema/indexes for investigation reports & lifecycle**
   - *Missing:* Replace overloaded `GraphNodeRow` JSON blobs when scaling past MVP.

## P3 — Operational Readiness
8. **External KMS/Vault secret management & off-host immutable audit sink**
9. **Postgres backup/restore drill & sensor-health/drop-rate SLO alerts**
10. **Isolated-lab Stage 6 containment approval (owner-gated)**
