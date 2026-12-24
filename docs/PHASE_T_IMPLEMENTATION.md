# Phase T — Final Polish & Release Freeze Implementation

> **Branch:** `feat/platform-v0.2-polish` (base `1fc37f5`, zero database migrations, no push/tags/release/deploy).

## Changes Made
1. **T1 — Studio Provider Failover Integration (`backend_api/gateway_service/studio_routes.py`)**:
   - Studio chat and agent test endpoints now resolve `build_provider_pool_from_env(use_singleton=True)` when no explicit per-agent `provider_pref` / `model_provider` override is set.
   - Records `profile_used`, `fallback_used`, `fallback_reason`, and `attempt_count` in assistant message metadata when using the pool.
   - Preserves explicit per-agent `LlmProviderClient` overrides and full backward compatibility.
2. **T2 — Memory Compaction Auto-Refresh (`dashboard_frontend/src/pages/KnowledgeMemoryPage.jsx`)**:
   - Calls `usePlatformStore.syncFromApi()` after successful compaction (preserving originals with `delete_sources: false`).
   - Updated `KnowledgeMemoryPage.test.jsx` to verify `syncFromApi` is called exactly once on success and zero times on cancel or API error.
3. **T3 — Code Hygiene (`backend_api/gateway_service/provider_pool.py`)**:
   - Removed the trailing blank line at EOF so `git diff --cached --check` passes cleanly (`exit 0`).
