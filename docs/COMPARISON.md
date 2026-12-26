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
