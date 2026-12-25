# PhantomNet V2.0 — Unified Security Event Pipeline

```text
Authorized Source (future, shadow mode) / Sanitized Offline Replay JSONL
  → Schema Normalization & Provenance Tagging (NormalizedTrafficEvent)
  → Data Quality Checks (missing/malformed timestamps, duplicate IDs/content, source count)
  → Deterministic Rule Detectors (ssh_detection.py, intrusion_detectors.py)
  → Unified 9-Agent Defence Core (defence_core.py — rules decide, agents explain/correlate)
  → Attack-Chain Reconstruction & Provenance Graph (v05_investigation_engine.py)
  → Direct Evidence-Reference Audit & Independent QA Challenge (v06_decision_quality.py)
  → Explainable Risk / Confidence / Consensus / Completeness / Calibration
  → Append-Only Analyst Lifecycle, Notes, Copilot Decisions & Intelligence Memory
```

## Non-Negotiable Invariants
- Rules and deterministic detectors decide detection; LLM explanations cannot override QA, policy, or human approval.
- Malformed/missing timestamps never crash ingestion or silently imply chronological certainty.
- Duplicate IDs and content are explicitly counted and penalized in `evidence_completeness` and `weighted_confidence`.
- Historical intelligence memory matches are always tagged `historical_only=True, is_current_fact=False`.
