# PhantomNet V0.5 — Attack-Chain Reconstruction & Evidence Graph

- `build_attack_chain_reconstruction()` produces a chronologically ordered `timeline` with `delta_seconds`, `total_span_seconds`, and `reconstructed_stages` explicitly labeled as synthetic hypotheses (`is_synthetic_hypothesis=True`).
- `build_evidence_intelligence_graph()` produces provenance-aware `nodes` (`investigation`, `finding`, `asset`, `evidence`, `chain`, `agent`) and `edges` (`contains_finding`, `source_of`, `targets`, `supports`, `reconstructs_chain`, `belongs_to_chain`, `analyzed:<status>`) rendered directly by D3 `InteractiveGraphCanvas.jsx`.
