# PhantomNet V0.4.2 — Agent Execution Verification

All 9 specialist agents were verified in `tests/test_v042_integration_acceptance.py` with spies proving genuine underlying module invocation (zero fake JSON):

| Agent | Underlying Function Verified | Status |
| --- | --- | --- |
| `network_traffic` | `compute_traffic_analytics()` | Verified called |
| `traffic_behaviour` | `analyze_network_behaviour()` | Verified called |
| `dns_intelligence` | `analyze_dns_metadata()` | Verified called |
| `protocol_intelligence` | `analyze_protocol_metadata()` | Verified called |
| `network_topology` | `build_network_topology()` | Verified called |
| `network_correlation` | `correlate_attack_chains()` | Verified called |
| `network_investigation` | Ordered timeline builder over normalized events | Verified executed |
| `network_risk_assessment` | `_risk_from_findings()` (severity separated from confidence) | Verified executed |
| `network_qa` | `validate_incident_claims()` + bounded optional LLM | Verified called |

- Execution modes (`deterministic_rule`, `llm`, `deterministic_fallback`, `skipped`, `failed`) are explicitly distinguished.
- When `use_llm=true` with no provider configured, `explanation.mode == "deterministic_fallback"` and `fallback_used == True`.
