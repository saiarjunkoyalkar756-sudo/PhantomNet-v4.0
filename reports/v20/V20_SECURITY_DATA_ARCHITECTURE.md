# PhantomNet V2.0 — Security Data Architecture

**Status:** Designed & contract-verified offline (`enforcement_enabled=false`, zero live sensors connected).

## Authorized Source Contracts
All future live sources must pass fail-closed written authorization (`backend_api/traffic_intel/shadow_ingestor.py`) before ingestion.

| Domain | Format / Example Source | Canonical Provenance | Key Required Fields | Converter / Existing Support |
|---|---|---|---|---|
| Identity / SSH | Linux `auth.log` | `offline_replay:auth` | `event_id`, `timestamp`, `source_id`, `outcome`, HMAC `account_token` | `scripts/authlog_to_replay_jsonl.py` |
| Firewall / Host | Windows `pfirewall.log` | `offline_replay:firewall` | `event_id`, `timestamp`, `source_id`, `destination_id`, `firewall_action`, `dest_port` | `scripts/pfirewall_to_replay_jsonl.py` |
| Network / DNS | Zeek `conn.log` / `dns.log` | `offline_replay:zeek` | `event_id`, `timestamp`, `source_id`, `destination_id`, `protocol_label`, `service`/`query` | `backend_api/traffic_intel/log_replay.py` |
| Application / Web | Sanitized HTTP access logs | `offline_replay:web` | `event_id`, `timestamp`, `source_id`, `uri`, `status`, `dest_port` | `backend_api/traffic_intel/intrusion_detectors.py` |
| Endpoint | Sanitized host/alert JSONL | `offline_replay:endpoint` | `event_id`, `timestamp`, `source_id`, `event_category` | `NormalizedTrafficEvent` contract |

## Boundary & Privacy Controls
- Strict `tenant_id` scoping on every row and API query.
- HMAC-SHA256 `account_token` pseudonyms (secret key external to repo/logs); password-spraying detection reports unavailable when no HMAC key is configured.
- All log and traffic text treated strictly as untrusted data (prompt-injection indicators flagged, never executed).
- No raw credentials, private keys, or unredacted personal data sent to any external LLM.
