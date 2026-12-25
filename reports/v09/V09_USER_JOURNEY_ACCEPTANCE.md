# PhantomNet V0.9 — User Journey Acceptance

Verified offline journey (with actual API contracts and persisted SQLite state in tests):
1. **Dashboard → Investigations (`/investigations`)**: Renders `UnifiedInvestigationHub` alongside existing case management.
2. **Overview & Report**: Shows `report_id`, `investigation_id`, `content_fingerprint`, outcome badge, separated Severity / Weighted Confidence / Evidence Strength / Priority cards, `risk_confidence_explanation`, and `cannot_conclude`.
3. **Evidence & Timeline**: Searchable, paginated (`25`/page) chronological table with `event_id`, timestamp validity (`valid` / `invalid/missing`), provenance, and link to `/evidence`.
4. **Agent Activity (9)**: Lists all 9 agents with execution status, mode, confidence, evidence ref count, limitations, disagreements, and explicit execution-vs-conclusion warning banner.
5. **QA & Challenges**: Displays rejected/downgraded challenges and consensus rationale.
6. **Historical Reports**: Dropdown switches persisted reports and resets timeline pagination cleanly (`setEvidencePage(0)`).
