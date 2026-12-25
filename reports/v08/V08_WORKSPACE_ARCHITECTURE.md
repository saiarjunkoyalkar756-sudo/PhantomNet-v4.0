# PhantomNet V0.8 — Workspace Architecture

`UnifiedInvestigationHub.jsx` is mounted directly inside `InvestigationsWorkspacePage.jsx` without duplicating backend APIs, routes, or storage tables.

## Tabs & Data Sources
1. **Overview & Report:** `fetchV06ReportsApi` (`limit=20, offset=0`) — historical report selector, `content_fingerprint`, separated Severity / Weighted Confidence / Evidence Strength / Priority cards, `risk_confidence_explanation`, observed vs. inferred vs. hypotheses, `cannot_conclude`, and link to `/evidence`.
2. **Evidence & Timeline:** Joined from V0.6 `timeline` / linked V0.5 `attack_chain_reconstruction.timeline` — shows `event_id`, timestamp, timestamp validity badge (`valid` / `invalid/missing`), `source_id -> destination_id`, provenance, and duplicate/malformed counts.
3. **Agent Activity (9):** Renders `agent_contributions` with explicit banner clarifying that `completed` execution status does not guarantee QA acceptance, plus `agent_disagreements`.
4. **QA & Challenges:** Renders `independent_challenge.challenges` and `consensus.reasons`.
