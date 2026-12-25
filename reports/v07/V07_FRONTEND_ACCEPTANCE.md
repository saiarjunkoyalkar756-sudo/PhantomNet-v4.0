# PhantomNet V0.7 — Frontend Acceptance

## Panel Reviewed & Enhanced
- `dashboard_frontend/src/components/platform/V06DecisionQualityPanel.jsx` (existing panel upgraded in place — no redundant dashboard created).

## New Operator Inspection Capabilities
- Historical decision-report selector (`<select aria-label="Select historical decision report">`) when >1 report exists.
- Degraded / Disputed status pill for `outcome === "disputed"` or `partial_agent_failure`.
- Canonical `content_fingerprint` prefix (`fp:...`) and `consensus.evidence_status`.
- Explicit `risk_confidence_explanation` below severity/confidence telemetry.
- Consensus rationale (`consensus.reasons`).
- Per-agent contribution status badges (`agent_contributions`) with failed agents highlighted in rose, plus `agent_disagreements`.
- Missing evidence flags, `cannot_conclude`, and `evaluation_limitations`.

## States Verified
- Loading, empty, error, success, degraded/disputed, and historical report switching are tested in `dashboard_frontend/src/components/platform/__tests__/V06DecisionQualityPanel.test.jsx`.
- All displayed values originate strictly from API responses (no hardcoded success fixtures).
