# PhantomNet V0.6 — Multi-Agent Collaboration

- Non-overwriting `agent_contributions` map keyed by `agent_id` across all 9 existing agents.
- Explicit disagreement preservation (`qa_vs_risk`, `partial_agent_failure`) without collapsing uncertainty into false certainty.
- Partial-failure isolation verified (`dns_intelligence` raising `RuntimeError` still yields completed assessment from surviving agents).
