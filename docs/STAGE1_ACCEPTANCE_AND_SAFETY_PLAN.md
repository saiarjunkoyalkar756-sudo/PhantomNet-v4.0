# PhantomNet Stage 1 — Acceptance & Safety Plan

**Status:** Specification only — **Stage 1 does NOT enable live blocking or real-world attack prevention**.

## Offline Fixture Acceptance Tests (Required Before Any Live Connection)
| Test ID | Scenario | Expected Result |
| --- | --- | --- |
| S1-01 | Valid Suricata EVE / Zeek / Wazuh / OTel JSON fixtures | Normalizes to canonical envelope with `data_origin="authorized_read_only"`, `is_synthetic=false`, `enforcement_executed=false` |
| S1-02 | Malformed JSON / missing timestamp | Rejected with `400`; zero partial writes |
| S1-03 | Oversized event (`>64 KB`) or batch (`>500`) | Rejected with `413` |
| S1-04 | Replayed `(tenant_id, source_provider, source_event_id)` | Deduplicated safely; single stored record |
| S1-05 | Cross-tenant spoofing (`tenant_id` mismatch in body) | Rejected or overridden to authenticated tenant; zero cross-tenant leakage |
| S1-06 | Secret/token embedded inside log `body` / `metadata` | Scrubbed via `scrub_sensitive_text` prior to storage and LLM context |
| S1-07 | Real-source finding flows to Phase X/W/AM | Creates Investigation + QA gate + halts at `awaiting_approval` (no self-approval, no blocking) |
| S1-08 | `PHANTOMNET_LIVE_TELEMETRY_ENABLED=false` kill switch | Rejects live ingestion attempts immediately |
| S1-09 | Synthetic vs real isolation | Real records never alter synthetic `evaluation_lab` metrics |

## Explicit Non-Goals for Stage 1
- No automated firewall modification, IP blocking, endpoint isolation, packet manipulation, or offensive scanning.
- Passing Stage 1 proves **authorized read-only ingestion and detection orchestration** — not automated attack prevention.
