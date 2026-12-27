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

## 4. Benchmark: AiSOC-Class Open-Source AI SOC Platforms

> **Scope note:** This section benchmarks PhantomNet against the open-source **AI Security Operations Center** category, using [AiSOC](https://github.com/beenuar/AiSOC) (AGPL-3.0) as the reference point. Capability claims for AiSOC below are taken from its public README as documented upstream; figures may have changed — corrections via Pull Request are invited, same as every other comparison in this file.

### 4.1 Where AiSOC-Class Platforms Lead Today (Honest)

AiSOC is the strongest public evidence that "open-source AI SOC" is a real, funded category (upstream reports ~9.6k stars, ~2,900 commits, funding by Cyble). PhantomNet is early-stage and **does not match** it on these axes today:

| Axis | AiSOC-class (per upstream README) | PhantomNet (current repo) |
|---|---|---|
| Detection library scale | ~3,524 executable rules drawn from a ~7,409-rule library | Versioned detections bound to canonical events, far smaller library |
| Data connectors | 100+ click-and-connect connectors (Splunk, Sentinel, Elastic, CrowdStrike, Okta, AWS, Kubernetes) | Exported logs, Wazuh forwarders, synthetic replay ([ingestion](../backend_api/traffic_intel/unified_pipeline.py)) |
| Storage breadth | "Full" profile: ClickHouse event lake, Neo4j entity graph, OpenSearch full-text search | PostgreSQL-first; optional Redpanda (`--profile streaming`) and Neo4j (`--profile neo4j`) |
| Community traction | Large community, funded sponsorship | Early-stage, pre-adoption |
| Delivery shape | 14 Python + 4 Go + 2 TypeScript services, Kafka spine, Next.js console | PostgreSQL-first Docker Compose stack with React/Vite dashboard |

The honest conclusion: **on breadth of ingestion and rule volume, AiSOC-class platforms win today.** PhantomNet's bet is not breadth — it is depth of governance per finding.

### 4.2 Where PhantomNet Differs by Design (Not by Deficiency)

These are deliberate inversions, not gaps to be closed in a hurry:

| Axis | AiSOC-class | PhantomNet |
|---|---|---|
| Response posture | Playbooks with approval workflow | **Fail-closed invariant:** all four containment adapters ship disabled by default; unapproved or unsigned request = no action ([phase 6](PHASE_6_GOVERNED_RESPONSE_READINESS.md)) |
| Evidence integrity | Auditable agent reasoning | **HMAC-signed append-only audit chain** over tenant events and approvals ([tenant isolation](tenant-isolation-and-audit-integrity.md)) |
| Investigation QA | LLM-agent triage with reasoning trace | Nine-agent investigation + **QA challenge & consensus** step before findings are promoted ([AI defence spec](PHANTOMNET_AI_DEFENCE_AGENT_SPEC.md)) |
| Validation | Documented evaluation methodology | **Executable** offline BAS harness + governed dry-run, committed to the repo ([BENCHMARKS.md](BENCHMARKS.md)) |
| License | AGPL-3.0 | MIT ([ADR-0001](adr/0001-license-decision.md)) |
| Default footprint | "core" profile ~8 GB RAM | PostgreSQL-first laptop-class profile |
| LLM usage | LLM gateway (Ollama, local model) | AI is **advisory only**: proposes, never disposes |

Both projects agree on the single most important principle — **the AI proposes, the human approves**. That convergence is worth stating explicitly: AiSOC-class platforms and PhantomNet are aligned against the same failure mode (autonomous LLM action), which is exactly the inversion of ARTEX-class autonomous attack tooling.

### 4.3 AiSOC Playbook: What PhantomNet Adopts Next

AiSOC's README/launch playbook is the category's quality bar. Each item below is mapped to a concrete PhantomNet work unit:

| # | AiSOC playbook practice | PhantomNet status | Action |
|---|---|---|---|
| 1 | Screenshots + demo GIF at top of README | Slots reserved, images pending ([capture guide](screenshots/README.md)) | Land T13 screenshot/GIF set |
| 2 | Deployment profiles with RAM budgets ("core" / "full" / "demo") | Partial (`worker` / `streaming` / `neo4j` profiles) | Document per-profile RAM budget in [OPEN_SOURCE_SELF_HOSTING.md](OPEN_SOURCE_SELF_HOSTING.md) |
| 3 | Dedicated "What it's not" limitations section | Already present ([README](../README.md#what-phantomnet-is-not)) | Keep synchronized with this file |
| 4 | Transparent evaluation methodology section | Partial ([BENCHMARKS.md](BENCHMARKS.md)) | Add per-detection precision/recall methodology to next benchmark refresh |
| 5 | Troubleshooting guide | Missing | Add `docs/TROUBLESHOOTING.md` |
| 6 | "Connect real data" quick path | Partial ([Wazuh guide](WAZUH_INTEGRATION_AND_MIGRATION_GUIDE.md)) | Add generic syslog/CSV ingestion quick-start |
| 7 | Threat intel enrichment (e.g., CISA KEV) | Missing | Roadmap candidate; must stay offline-importable to keep the loopback-first posture |
| 8 | Funded / sponsorship transparency | N/A | Covered by [GOVERNANCE.md](../GOVERNANCE.md) and [SUPPORT.md](../SUPPORT.md) |

**Positioning sentence extended:** *AiSOC-class platforms prove open-source AI SOCs can scale breadth; PhantomNet proves one can be governed by design — depth over breadth, evidence over volume.*
