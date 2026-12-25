# PhantomNet V0.6 — Architecture

Reuses V0.5 (`run_v05_investigation`) and V0.4.1's 9 existing specialist agents (`NETWORK_SPECIALIST_AGENTS`) without duplicate agents or new DB migrations:
`events -> run_v05_investigation() -> build_evidence_intelligence() -> analyze_agent_disagreements() -> run_independent_challenge() -> compute_evidence_weighted_consensus() -> build_explainable_risk_intelligence() -> GraphNodeRow(graph_scope="v06_decision_report")`.
