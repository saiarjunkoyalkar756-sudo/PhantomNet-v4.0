# PhantomNet V0.9 — Trust & Evidence Review

- **Observed vs. Inferred:** Preserved distinctly in graph edges (`relation_kind`), `UnifiedInvestigationHub`, and `EvidenceExplorerPage`.
- **Evidence-reference audit:** `agent_ref_audit` validates both report `evidence_refs` and each agent's `evidence_references` against supplied `events_by_id`.
- **Timestamp integrity:** Malformed and missing timestamps are preserved and flagged (`invalid/missing`), never silently rewritten or crashing `ssh_detection.py` / `intrusion_detectors.py`.
- **Duplicates, contradictions & missing context:** Tracked explicitly via `duplicate_event_id_list`, `missing_evidence`, `agent_disagreements`, `independent_challenge`, and `cannot_conclude`.
- **Execution vs. conclusion:** Explicitly separated in the `Agent Activity (9)` warning banner.
