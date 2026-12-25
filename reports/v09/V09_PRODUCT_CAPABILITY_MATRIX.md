# PhantomNet V0.9 — Product Capability Matrix

| Capability | Status | Scope / Notes |
|---|---|---|
| Deterministic SSH, web, scan, exfil, attack-chain detection | Implemented & Tested | Offline synthetic / exported logs only |
| 9-agent unified defence core (`V0.4.1`/`V0.4.2`) | Implemented & Tested | Deterministic mode verified; partial failure isolated |
| Attack-chain reconstruction & D3 evidence graph (`V0.5`) | Implemented & Tested | `limit`/`offset` pagination verified |
| Decision quality, consensus, QA challenge (`V0.6`/`V0.7`) | Implemented & Tested | Direct `agent_ref_audit`, `content_fingerprint`, `cannot_conclude` |
| Independent offline synthetic eval (`n=14`) | Implemented & Tested | `14/14` passed, `synthetic_only: true` |
| Unified Investigation Hub & Evidence Explorer (`V0.8`/`V0.9`) | Implemented & Tested | Keyboard nav, memoized filter/pagination, `aria-live` |
| Real-LLM single- vs. multi-agent evaluation | Designed / Unverified | No local LLM key configured; no mock substituted |
| Live telemetry ingestion / Stage 4 shadow mode | Disabled | Requires written authorization JSON |
| Live containment / blocking / 4 live adapters | Disabled | `enforcement_enabled=false`, `0` calls |
| EC2 VPS live browser verification (V0.4–V0.9) | Unverified | Local commits not pushed or deployed |
