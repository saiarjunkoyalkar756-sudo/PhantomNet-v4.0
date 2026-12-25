# PhantomNet — Network & Traffic AI Intelligence Architecture

**Version:** `1.0.0` (`backend_api/traffic_intel/network_intelligence.py`)  
**Routes:** `backend_api/gateway_service/traffic_intel_routes.py` (`/api/platform/traffic-intelligence/network/*`)  
**Migrations Added:** `0` (`a7b8c9d0e1f2` preserved)

## Pipeline
```text
Synthetic Fixtures -> normalize_event -> evaluate_data_quality
  -> compute_traffic_analytics / analyze_dns_metadata / analyze_protocol_metadata
  -> analyze_network_behaviour (deterministic baselines)
  -> build_network_topology (evidence-backed edges only)
  -> correlate_events (time-window & asset correlation)
  -> run_network_intelligence_analysis (Level A: 0 agents | Level B: 6 agents | Level C: 9 agents incl. independent network_qa)
  -> GraphNodeRow(graph_scope='network_intelligence_run') + ExecutionEventRepository audit event
```

## Nine Specialized Network AI Agents
`network_traffic`, `traffic_behaviour`, `dns_intelligence`, `protocol_intelligence`, `network_topology`, `network_correlation`, `network_investigation`, `network_risk_assessment`, `network_qa` (independent, `can_self_approve=False`).

## Governance States (Enforced)
`SYNTHETIC`, `OFFLINE_REPLAY`, `OBSERVATION_DESIGNED`, `LIVE_TELEMETRY_DISABLED`, `ENFORCEMENT_DISABLED`.
- `live_telemetry_enabled=False`, `enforcement_enabled=False`, `enforcement_executed=False`, `is_simulated=True`, `is_synthetic=True`.
- `encrypted_payload_visibility=False`, `sensitive_content_collected=False`, `confirmed_tunnelling=False`, `fabricated_relationships=False`, `missing_telemetry_treated_as_benign=False`.
