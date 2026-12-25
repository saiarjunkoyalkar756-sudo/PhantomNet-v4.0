# PhantomNet V1.1 — Workspace Integration Summary

| Workspace | Route | Integration Completed |
|---|---|---|
| Overview | `/overview` | Reads URL context, matches requested report or flags missing/malformed ID, propagates context across all 5 lifecycle links |
| Traffic Intelligence | `/traffic-intelligence` | Displays context strip when `investigation_id`/`report_id` present with deep links to Investigation Hub, Evidence Explorer, and Defence Readiness |
| Investigations | `/investigations` | Restores selected report from URL, syncs browser Back/Forward, writes URL on dropdown switch (`replace: false`), links back to all sibling workspaces |
| Evidence | `/evidence` | Reads `evidence_id` to initialize graph focus, preserves context on link back to `/investigations` |
| Defence Readiness | `/defence-readiness` | `V06DecisionQualityPanel` reads/writes `investigation_id` & `report_id` URL params without re-executing analysis |
