# PhantomNet Stage 1 — Telemetry Adapter Specifications

**Status:** Specification only (no live collectors or network sockets implemented).

## 1. Canonical Normalized Event Envelope
```json
{
  "event_id": "tel_<uuid>",
  "tenant_id": "<authenticated-tenant-uuid>",
  "source_provider": "suricata | zeek | wazuh | otel",
  "source_event_id": "<provider-unique-id>",
  "timestamp_utc": "2026-12-24T16:00:00Z",
  "src_id": "<normalized-source-or-redacted>",
  "dst_id": "<normalized-dest-or-redacted>",
  "protocol": "tcp | udp | dns | http | tls | app",
  "category": "alert | connection | dns | auth | audit | anomaly",
  "severity": "low | medium | high | critical",
  "data_origin": "authorized_read_only",
  "is_synthetic": false,
  "provenance_sha256": "<sha256-of-canonical-raw-payload>",
  "enforcement_executed": false,
  "metadata": {}
}
```

## 2. Source-to-Canonical Mappings
| Source Format | `source_event_id` | `timestamp_utc` | `category` | `severity` | Key Fields |
| --- | --- | --- | --- | --- | --- |
| **Suricata EVE JSON** | `flow_id` + `event_type` | `timestamp` | `alert` / `connection` / `dns` | Mapped from `alert.severity` (`1→critical, 2→high, 3→medium`) | `src_ip`, `dest_ip`, `proto`, `alert.signature_id` |
| **Zeek JSON (`conn.log`/`dns.log`)** | `uid` | `ts` (epoch → ISO-8601 UTC) | `connection` / `dns` | Default `low` (rule engine scores) | `id.orig_h`, `id.resp_h`, `proto`, `conn_state`, `query` |
| **Wazuh Alerts JSON** | `id` | `timestamp` | `alert` / `auth` | Mapped from `rule.level` (`>=12→critical, >=8→high, >=4→medium`) | `agent.id`, `rule.id`, `rule.groups`, `data.srcip` |
| **OpenTelemetry Logs JSON** | `trace_id` + `span_id` | `time_unix_nano` (→ ISO-8601 UTC) | `audit` / `anomaly` | Mapped from `severity_number` | `resource.attributes`, `body`, `attributes` |

## 3. Ingestion Validation & Limits
- Max single event size: `64 KB`; max batch size: `500` events / `4 MB`.
- Replay protection: unique `(tenant_id, source_provider, source_event_id)` deduplication window (`24h`).
- Reject unknown `source_provider`, missing `timestamp_utc`, or payload-supplied `tenant_id` mismatching authenticated caller.
- All adapters are strictly **read-only consumers** with zero outbound enforcement APIs.
