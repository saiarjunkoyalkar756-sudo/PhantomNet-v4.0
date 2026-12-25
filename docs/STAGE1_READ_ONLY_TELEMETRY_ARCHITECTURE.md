# PhantomNet Stage 1 — Authorized Read-Only Telemetry & Detection Architecture

**Status:** Architecture & adapter specification only — **NO live connections or blocking enabled**.
**Safety Invariant:** `PHANTOMNET_LIVE_TELEMETRY_ENABLED=false` (default), `enforcement_enabled=false`, `enforcement_executed=false`.

## 1. Pipeline Overview (Passive Read-Only Only)
```text
[Authorized Source: Wazuh / Zeek / Suricata / OTel JSON]
        │  (TLS + tenant-scoped token + replay ID + size cap)
        ▼
[Ingestion Contract] ──▶ rejects malformed / oversized / duplicate / untrusted records
        │
        ▼
[Canonical Normalizer] ──▶ UTC timestamp, redacted fields, SHA-256 provenance hash
        │
        ▼
[Deterministic Detection Engine] ──▶ emits structured Findings (NO blocking!)
        │
        ▼
[Existing PhantomNet Loop] ──▶ Investigation (Phase X) -> Multi-Agent (Phase W)
                           ──▶ Knowledge (Phase Y) -> QA Gate (Phase AM)
                           ──▶ Human Approval Gate (NO self-approval, NO enforcement)
```

## 2. Core Boundaries
- **Read-only guarantee:** Ingestion adapters accept telemetry records only; they hold **zero** firewall, EDR, cloud-IAM, or host-isolation credentials.
- **Tenant isolation:** Every incoming batch binds to an authenticated `tenant_id`; cross-tenant spoofing fields in the payload are ignored/rejected.
- **Data provenance:** Each normalized event preserves `data_origin="authorized_read_only"`, `source_provider`, `source_event_id`, `ingested_at_utc`, and `provenance_sha256`.
- **Synthetic vs real separation:** Real-source records are tagged `is_synthetic=false` and **never** silently mixed into synthetic evaluation-lab benchmarks (`is_synthetic=true`).
- **Secret & PII redaction:** Pass all string fields through `scrub_sensitive_text` before persistence or LLM context injection (`<untrusted_memory_data>`).

## 3. Promotion Gate Before Any Live Lab Connection
Connecting even to an owned local lab stream requires:
1. Explicit owner sign-off authorizing the specific source host/network.
2. Offline fixture parser tests passing 100% (valid, malformed, oversized, replay, cross-tenant, secret-redaction).
3. Separate read-only ingestion credentials and documented kill switch (`PHANTOMNET_LIVE_TELEMETRY_ENABLED=false`).
