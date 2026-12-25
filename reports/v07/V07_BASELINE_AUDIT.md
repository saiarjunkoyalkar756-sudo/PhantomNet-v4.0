# PhantomNet V0.7 — Baseline & Architecture Audit

## 1. Repository Baseline
- **Branch:** `feat/platform-v0.2-polish`
- **HEAD (pre-V0.7):** `681a9ba7e42549fc1418c24c37feda579199a0ed` (`feat(v0.6): unified AI defence intelligence and decision quality engine`)
- **Protected files:** Confirmed untouched and unstaged (`backend_api/shared/database.py`, `main.py`, `tests/test_studio_phase5.py`, `a7b8c9d0e1f2_add_exploration_graph.py`, `backend_api/exploration_graph_service/`, `docs/PHASE_U_*`, `files.txt`, `m`).
- **Safety posture:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`. All 4 live adapters/transports remain disabled.

## 2. Existing V0.6 Architecture Reviewed
- `backend_api/runtime/v06_decision_quality.py` (`V06_ENGINE_VERSION = "0.6.0"`)
- `backend_api/runtime/v05_investigation_engine.py` (`V05_ENGINE_VERSION = "0.5.0"`)
- `backend_api/gateway_service/traffic_intel_routes.py` (`POST /v06/analyze`, `GET /v06/reports`, `GET /v06/reports/{report_id}`)
- `dashboard_frontend/src/components/platform/V06DecisionQualityPanel.jsx`
- `dashboard_frontend/src/components/platform/V05InvestigationPanel.jsx`
- `tests/test_v06_decision_quality.py`
- `reports/v06/*`

## 3. Concrete Gaps & Defects Identified
1. **Dangling/fabricated evidence references checked only indirectly:** `run_independent_challenge()` inspects `qa["rejected_claims"]` for `"unknown_event_ids"`, but does not independently audit `v05_report["evidence_refs"]` or each agent's `evidence_references` against `events_by_id`.
2. **Malformed timestamps ignored by V0.6 evidence intelligence:** `build_evidence_intelligence()` detects *missing* timestamps (`not str(e.timestamp or "").strip()`), but does not incorporate malformed timestamp warnings from `v05_report["attack_chain_reconstruction"]["timestamp_warnings"]`.
3. **Duplicate-ID overwrite and missing traceability lists:** `events_by_id` silently overwrites duplicates; `build_evidence_intelligence()` returns counts (`duplicate_event_ids`, `duplicate_content_count`) without listing the affected IDs or missing-timestamp event IDs.
4. **No explicit `risk_confidence_explanation` or `cannot_conclude` list:** `build_explainable_risk_intelligence()` separates severity and confidence numerically, but does not explain *why* they diverge (e.g., critical severity / low confidence vs. low severity / high confidence) or explicitly enumerate what the system cannot conclude.
5. **Ambiguous `insufficient_evidence` semantics on benign events:** When valid benign events produce zero rule findings, `evidence_refs` is empty, triggering `insufficient_evidence` without distinguishing `"no_source_events"` from `"no_rule_findings_in_supplied_events"`.
6. **No deterministic `content_fingerprint`:** Reports lack a canonical SHA-256 fingerprint over normalized inputs and analytical outputs to prove determinism across repeated runs (separate from unique `report_id`).
7. **Incomplete `V06DecisionQualityPanel.jsx` inspection UX:** Displays only the latest report (no historical selector), omits per-agent contributions, agent disagreements, missing evidence, `cannot_conclude`, `risk_confidence_explanation`, and explicit consensus rationale (`reasons`).
8. **Missing `offset` pagination on `GET /v06/reports`:** Supports `limit` (`1..100`) only.

## 4. Preservation Strategy
- Preserve all V0.5 and V0.6 function signatures, endpoint URLs, and response keys.
- Add new explainability/traceability fields additively (`risk_confidence_explanation`, `cannot_conclude`, `evidence_status`, `content_fingerprint`, `malformed_timestamp_event_ids`, `duplicate_event_id_list`, `agent_ref_audit`).
- Do **not** add new agents or database migrations.
