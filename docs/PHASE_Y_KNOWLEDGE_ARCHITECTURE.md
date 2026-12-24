# PhantomNet Phase Y — Knowledge & Memory Architecture

## Design Decision
Phase Y extends PhantomNet's existing `memory_service.py` and `MemoryRecordRow` using `GraphNodeRow(graph_scope="knowledge_meta", node_type="knowledge_record")` — requiring **zero new database migrations** and **zero mandatory external vector databases**.

## Epistemic Knowledge Types
1. `verified_fact`
2. `hypothesis` (cannot be marked `verified`)
3. `observation`
4. `lesson_learned`
5. `investigation_summary`
6. `recommendation`
7. `policy_rule`
8. `historical_decision`
9. `superseded`

## Retrieval Honesty
- `retrieval_mode`: `hybrid_keyword_tag_recency_confidence_provenance`
- `semantic_vector_enabled`: `false`
- Combines keyword/tag overlap, exponential recency decay, effective confidence, source-reliability weight, and duplicate fingerprint penalty.
- Retrieved context for investigations and agents is wrapped using `format_untrusted_memory_context(...)` (`<untrusted_memory_data>`), treating knowledge as data rather than executable instructions.

## Lifecycle & Versioning
- `supersede_knowledge_record` preserves prior records (`lifecycle_state="superseded"`, `superseded_by_id`) and merges `evidence_ids` into the new version (`version = prior + 1`, `supersedes_id`).
- `detect_knowledge_conflicts` flags active records sharing `subject_key` with opposing polarity without deleting either record.

## Phase W & Phase X Integration
- `ROLE_KNOWLEDGE_ACCESS` restricts knowledge types returned per specialized agent role (`evidence`, `policy_evaluation`, `investigation`, etc.).
- `retrieve_knowledge_for_investigation` and `record_investigation_lesson` link structured knowledge directly to Phase X investigations and `trace_id`.

## Security & Safety Boundaries
- Tenant isolation on every query and mutation.
- `scrub_sensitive_text` and `scrub_trace_payload` redact secrets before persistence.
- Length caps enforced (`title <= 256`, `content <= 8000`).
- Simulation-only (`is_synthetic=True`, `simulation_only=True`).
