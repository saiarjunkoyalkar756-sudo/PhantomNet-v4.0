# Phase J — Intelligence & Persistent Memory

> **Status:** Implemented in `backend_api/runtime/memory_service.py` with zero database migrations and no external vector database required.

## 1. Hybrid Scoped Retrieval (`search_memory_records`)
Combines four transparent, deterministic scoring signals:
- **Keyword & tag overlap** (`title` = 4, `tags` = 3, `content` = 1)
- **Recency bonus** (smooth decay over 14-day scale)
- **Effective confidence** (exponential 90-day half-life decay while preserving stored base `confidence`)
- **Provenance / epistemic bonus** (`verified_fact` = 1.5, `ai_summary` = 0.75, `hypothesis` = 0.25)

Enforces **strict tenant isolation** and **agent isolation** (records tagged `agent:<other>` are hidden unless tagged `shared` / `scope:shared`). Every result includes `epistemic_kind`, `effective_confidence`, and `score_breakdown`.

## 2. Memory Lifecycle
- `find_duplicate_memories` (`POST /api/platform/memory/deduplicate`) — normalized SHA-256 fingerprint across title/content.
- `compact_memories` (`POST /api/platform/memory/compact`) — folds ≥2 records into one provenance-preserving `ai_summary` record referencing all original `source_ids` (preserves originals unless `delete_sources=true`).
- `cleanup_expired_memories` (`POST /api/platform/memory/cleanup`) — dry-run-by-default TTL purge that always skips `pinned` records.

## 3. Safe Agent Memory Integration
- `format_untrusted_memory_context` wraps retrieved memory inside `<untrusted_memory_data>` tags, escapes closing tags, scrubs API keys/tokens, deduplicates already-injected IDs, and enforces `max_chars`.
- `AutonomousPlanner.plan_next` retrieves scoped ranked memory and records `memory_ids_used` and `memory_count` in the `planner.plan_created` execution event payload.

## 4. Limitations
- Uses deterministic keyword/tag/recency/confidence/provenance ranking on PostgreSQL/SQLite — **not** dense vector/embedding semantic search.
- Agent scoping uses the `agent:<key>` tag convention rather than a separate join table (keeps schema migration-free).
