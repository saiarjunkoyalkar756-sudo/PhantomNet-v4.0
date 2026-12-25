# PhantomNet — AI Defence Specialist Agent Specification

All 10 specialist agents map directly onto PhantomNet's existing `multi_agent.py` role registry (`SPECIALIST_AGENTS` in `backend_api/runtime/ai_defence_engine.py`).

| # | Role Key | Title | Existing Role Ref | Verified Facts? | Self-Approve? | Core Responsibility |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `detection_intelligence` | Detection Intelligence Agent | `detection_triage` | No | No | Classifies synthetic events & flags potential false positives |
| 2 | `investigation` | Investigation Agent | `investigation` | No | No | Builds timelines, separates facts vs. hypotheses, notes missing evidence |
| 3 | `threat_intelligence` | Threat Intelligence Agent | `threat_intel` | No | No | Adds non-operational contextual enrichment to synthetic scenarios |
| 4 | `evidence` | Evidence Agent | `evidence` | **Yes** | No | Validates provenance, completeness, and integrity references |
| 5 | `correlation` | Correlation Agent | `correlation` | No | No | Identifies relationships across synthetic events & findings |
| 6 | `risk_analysis` | Risk Analysis Agent | `risk_assessment` | No | No | Computes severity score, risk tier, confidence, and uncertainty |
| 7 | `defence_strategy` | Defence Strategy Agent | `policy_evaluation` | No | No | Proposes governed defensive options with trade-offs |
| 8 | `recovery` | Recovery Agent | `recovery_planning` | No | No | Generates simulated recovery plans & verification checklists |
| 9 | `quality_assurance` | QA Agent | `quality_assurance` | No | No | Independently audits completeness, contradictions & unsupported claims |
| 10 | `learning` | Learning Agent | `knowledge_curation` | No | No | Extracts lessons learned from completed synthetic outcomes |

## Non-Negotiable Agent Invariants
1. **No self-approval:** `can_self_approve=False` for every agent.
2. **Independent QA:** `quality_assurance` evaluates outputs produced by other agents and surfaces disagreements in `agent_consensus.disagreements`.
3. **Facts vs. hypotheses:** Only `evidence` marks verified facts; hypotheses must retain `confidence` and explicit `uncertainty`.
4. **Simulation-only:** `enforcement_executed=False`, `is_simulated=True`.
