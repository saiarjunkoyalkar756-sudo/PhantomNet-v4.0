# PhantomNet v4.0 Firewall / EDR / SIEM Gap Report

| Capability | Status | Evidence / File |
| :--- | :--- | :--- |
| Packet-level filtering & stateful inspection | **MISSING** | Not implemented; HTTP/API gateway only (`backend_api/gateway_service/main.py`) |
| Network-wide enforcement vs gateway-only blacklist | **PARTIAL** | Gateway `blacklist_middleware` (`main.py:319`) + AWS SG / Wazuh adapter stubs (`soar_engine/governed_containment.py`) |
| Host process & file prevention (FIM) | **PARTIAL** | Agent boundary in `phantomnet_agent/` (no kernel/eBPF prevention yet) |
| Kernel-level hooks (eBPF / auditd / ETW) | **MISSING** | Not implemented in `phantomnet_agent/` |
| Tamper protection of the agent | **MISSING** | No signed self-protection / anti-tamper service |
| Ransomware rollback | **PARTIAL** | Containment action rollback exists (`governed_containment.py`), not filesystem VSS/snapshot rollback |
| Device control (USB / peripheral blocking) | **OUT OF SCOPE** | Not implemented |
| Vulnerability prevention (virtual patching / SCA) | **MISSING** | `vulnerability_scanner_service` & `vulnerability_management_service` are retired (`410`) |
| High availability | **PARTIAL** | Self-hosted Compose (`deploy/self-hosted/docker-compose.yml`), single-node by default |
| Performance under load | **PARTIAL** | Measured via `scripts/benchmark_canonical_soc.py` and `scripts/run_resilience_stress.py` |
| Third-party testing | **MISSING** | Internal pytest/vitest/resilience harnesses only |

## Accurate Positioning Statement
PhantomNet v4.0 is a **composable, governed SOC & SOAR control plane** with event ingestion, correlation, tenant-scoped alerting, HMAC-signed containment governance, and an opt-in automatic blocking tier (`off` by default). It **does not** replace a perimeter next-gen firewall or kernel-level EDR yet.

## Prioritised Enterprise Roadmap
1. **P0:** Wire `auto_response_tier.py` into `governed_api.py` + PostgreSQL RLS + `tenant_id` on `blacklisted_ips`.
2. **P1:** Add ClickHouse + Vector raw log pipeline and Sigma rule compiler in `correlation_engine`.
3. **P2:** Upgrade `phantomnet_agent` with eBPF/auditd process hooks, FIM, host firewall enforcement, and mTLS.
