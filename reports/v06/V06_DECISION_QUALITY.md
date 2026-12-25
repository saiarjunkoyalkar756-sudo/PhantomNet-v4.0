# PhantomNet V0.6 — Decision Quality

- Independent challenge stage rejects fabricated/unknown evidence refs (`fabricated_evidence_ref`) and uncorroborated assumptions (`uncorroborated_compromise_assumption`), and downgrades `high_risk_low_confidence`, `qa_vs_risk`, and `partial_agent_failure`.
- Evidence-weighted consensus does **not** average confidence scores; outputs `consensus`, `disputed`, or `insufficient_evidence` with explicit penalty reasons and limitations.
- Risk intelligence separates `severity`, `risk_score`, `confidence`, `evidence_strength`, `potential_impact`, `uncertainty`, and `investigation_priority`.
