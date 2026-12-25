# PhantomNet V0.3 — AI Agent Validation

- **Unified Orchestrator:** `backend_api/runtime/ai_defence_engine.py` (`13` lifecycle stages, `10` specialist roles, `can_self_approve=False`).
- **Network AI Pillar:** `backend_api/traffic_intel/network_intelligence.py` (`9` specialized network agents, Levels A/B/C).
- **Verified Invariants:**
  - Rules decide detection (`detect_ssh_incidents()`, `correlate_attack_chains()`).
  - Content-checked QA (`validate_incident_claims()`) rejects uncited, unknown-ID, or content-contradicted claims (`test_ai_defence_engine_ssh_e2e.py`).
  - Optional LLM output can **never** override QA verdict, policy, human approval, or `enforcement_enabled=false` (verified with both `use_llm=False` and adversarial `use_llm=True`).
  - LLM runtime exceptions/timeouts fall back cleanly to `deterministic_fallback`, with `PHANTOMNET_LLM_MAX_TOKENS_PER_CALL` clamped `32..512` (`test_stage3_hardening.py`).
- **Honest Limitation:** Live LLM single-agent vs. multi-agent comparison was **not** executed locally because no local LLM API key is configured (`no mock substituted`).
