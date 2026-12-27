# PhantomNet Comparison Matrix

> **Honest positioning:** PhantomNet does **not** claim to replace a full commercial SIEM, EDR, or mature open-source manager stack. Maintainers of any compared project are invited to submit corrections via Pull Request.

## 1. Defensive Platform Comparison

| Capability | PhantomNet (current repo) | Wazuh | Elastic Security | Security Onion |
|---|---|---|---|---|
| Self-hosted, no mandatory cloud dependency | Yes ([community compose](../deploy/community/docker-compose.yml)) | Yes | Yes (heavier stack) | Yes (heavier stack) |
| Detection evidence bound to canonical events | Native ([unified_pipeline.py](../backend_api/traffic_intel/unified_pipeline.py)) | Rules + alerts | Detection rules | Aggregated alerts |
| Governed, fail-closed response with HMAC-signed audit | Native invariant (adapters disabled by default; [dry-run](../scripts/run_wazuh_governed_response_dry_run.py)) | Active response | OSQuery / workflow actions | Limited |
| Built-in BAS / synthetic validation harnesses | Native ([evaluate_v07_independent.py](../scripts/evaluate_v07_independent.py)) | No | No | No |
| Default profile footprint | PostgreSQL-first laptop class (optional Redpanda/Neo4j profiles) | Manager + agents | Elastic stack | Dedicated VM |
| Case & investigation lifecycle | Native append-only lifecycle ([V1.3](BENCHMARKS.md)) | Limited / external | Cases | External / integrated tools |

### Where Each Tool Wins
- **Wazuh:** Mature cross-platform endpoint agent ecosystem, compliance reporting, and large community rule library. Pair with PhantomNet rather than replacing it ([Wazuh guide](WAZUH_INTEGRATION_AND_MIGRATION_GUIDE.md)).
- **Elastic Security:** Full-text search at massive scale, mature SIEM query language, and broad commercial integrations.
- **Security Onion:** Comprehensive network sensor suite (Zeek/Suricata/PCAP) out of the box on dedicated hardware.
- **PhantomNet:** Opinionated evidence-bound investigation, multi-agent QA challenge, and fail-closed human-governed response with HMAC audit integrity.

## 2. Conceptual Mirror Map (Offensive vs. Defensive)

| Red Side (ARTEX-class offensive automation) | Blue Side (PhantomNet) |
|---|---|
| Planner dispatches intents | Correlation engine evaluates versioned rules |
| Workers execute tools | Specialist agents & governed BAS scenarios run in controlled scope |
| Findings bind request/response proof | Detections bind canonical events and MITRE evidence |
| Interception gate approves commands | Approval gate signs containment requests |
| Exploration / asset graph | Evidence graph + optional Neo4j profile |
| Noise governor paces targets | Bounded alert suppression paces analysts |

## 3. PhantomNet as the Opposite of ARTEX-Class Automation

> **Positioning sentence:** *ARTEX automates the attack; PhantomNet governs the defense.*
>
> **Scope note:** This section describes an *ARTEX-class* tier of offensive-automation tooling (autonomous agents that plan and execute attacks against targets) at the category level. It does not assert specific internal implementation details of any named product.

Every design axis of PhantomNet is deliberately inverted from the offensive-automation pattern:

| Axis | ARTEX-class offensive automation | PhantomNet (defensive governance) |
|---|---|---|
| Core question | "How do I get into this system?" | "How do I prove what happened, and contain it safely?" |
| Target estate | Systems under engagement authorization only | The operator's **own** estate: exported logs, Wazuh forwarders, synthetic replay ([architecture](../README.md#architecture)) |
| Network posture | Callbacks outward to attacker-controlled infrastructure | **Loopback-first:** all services self-host locally; no mandatory cloud egress ([networking](NETWORKING_SECURITY_HARDENING.md)) |
| Agent autonomy | Agents execute offensive actions autonomously | AI is **advisory**: nine-agent investigation + QA consensus propose; only humans dispose ([AI defence spec](PHANTOMNET_AI_DEFENCE_AGENT_SPEC.md)) |
| Blast radius | State changes on the target | **Fail-closed:** unapproved or unsigned response = no action; all four containment adapters ship **disabled by default** ([phase 6](PHASE_6_GOVERNED_RESPONSE_READINESS.md)) |
| Evidence model | Black-box: proof attached to requests/responses | **Evidence-bound:** every detection cites canonical events; audit chain is append-only and HMAC-signed ([tenant isolation](tenant-isolation-and-audit-integrity.md)) |
| Verification artifact | Exit code of a successful exploit | Reproducible **offline evaluation harness** — synthetic scenarios + governed dry-run ([BENCHMARKS.md](BENCHMARKS.md)) |
| License & transparency | Typically closed or restricted | MIT; inspectable rules, versioned detections, public ADRs ([ADR-0001](adr/0001-license-decision.md)) |
| Distribution model | Per-customer product | Community, self-hosted, PR-correction-invited comparisons (this file) |
| Data flow direction | Exfiltrates data outward | Ingests telemetry inward; pseudonymization via HMAC before storage |

### What Is Deliberately NOT Mirrored

PhantomNet contains **no offensive capability surface**: no scanning, exploitation, credential guessing, wordlists, or reverse-engineering tooling ([What PhantomNet Is NOT](../README.md#what-phantomnet-is-not)). The only "red-side" artifact in the repo is the **synthetic attack simulation harness** ([simulate_attacks.sh](../simulate_attacks.sh), [simulate_comprehensive_attacks.py](../simulate_comprehensive_attacks.py)): it replays *known offensive techniques as test fixtures against the operator's own lab* to prove that detections and governed response actually fire. In other words, red-team knowledge is consumed as **defense test data**, never shipped as an attack capability — the exact inverse of how an ARTEX-class platform treats the same knowledge.

### Where the Mirror Is Honest About Limits

- PhantomNet is a **governance and investigation layer**, not an EDR: it does not ship endpoint agents. Pair it with Wazuh or similar ([integration guide](WAZUH_INTEGRATION_AND_MIGRATION_GUIDE.md)).
- All committed evaluations are offline, synthetic, or Docker-lab dry-run ([honest scope](../README.md)); live containment adapters remain disabled until an operator explicitly enables and signs them.
- Mature open-source defenders (Wazuh, Elastic Security, Security Onion) each beat PhantomNet on specific axes — see [Section 1](#1-defensive-platform-comparison). That acknowledgment is part of the credibility model: comparisons are evidence-based and correction-invited.

For a deeper architecture-level breakdown, see [ARTEX_ARCHITECTURE_COMPARISON.md](ARTEX_ARCHITECTURE_COMPARISON.md) and the defensive validation report [ARTEX_PHANTOMNET_DEFENSIVE_VALIDATION_REPORT.md](ARTEX_PHANTOMNET_DEFENSIVE_VALIDATION_REPORT.md).
