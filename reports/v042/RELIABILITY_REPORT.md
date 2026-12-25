# PhantomNet V0.4.2 — Reliability Report

Verified behaviours:
- Invalid input (`records: []`) returns HTTP `422`.
- Missing LLM provider with `use_llm=true` cleanly returns `deterministic_fallback` (`fallback_used=True`).
- LLM runtime exception/timeout falls back gracefully and clamps `max_tokens` (`32..512`, `test_stage3_hardening.py`).
- Partial agent failure (`dns_intelligence` raising `RuntimeError`) marks only that agent `failed` and preserves all other agents' findings (`test_v04_unified_defence_core.py`).
- Duplicate dispatch prevented per `investigation_id`.
- Restart recovery verified via file-backed SQLite engine disposal & reload.
- QA rejects uncited, unknown-ID, and content-contradicted claims even under adversarial LLM output.
- Audit chain detects altered, deleted interior, reordered, and tail-truncated rows (via pinned checkpoint).
