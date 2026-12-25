# PhantomNet V0.3 — End-to-End Acceptance Record

## Verified Offline Acceptance Lifecycle
Tested end-to-end across:
- `tests/test_phase3_ssh_e2e_scenarios.py` (`11/11` passed)
- `tests/test_stage2_product_path_api.py` (`1/1` passed)
- `tests/test_ai_defence_engine_ssh_e2e.py` (`2/2` passed)
- `tests/test_governance_invariants.py` (`2/2` passed)
- `tests/test_stage3_hardening.py` (`2/2` passed)
- `tests/test_stage4_shadow_ingestor.py` (`2/2` passed)
- `tests/test_stage5_detection_expansion.py` (`4/4` passed)
- `tests/test_stage5_intrusion_api.py` (`1/1` passed)
- `tests/test_pfirewall_replay.py` (`1/1` passed)

Full chain proven with zero live adapter calls (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`):
`raw logs -> parse (HMAC account_token) -> replay (committed) -> normalize -> detect -> correlate -> content-checked QA -> risk/proposal -> human approve/reject (no self-approval) -> simulate -> verify -> rollback -> HMAC chained audit + pinned checkpoint`.

## Not Accepted Yet (External / Owner-Gated)
- Live EC2 VPS deployment & browser check of Stage 2 `<SshIncidentsPanel />`.
- Fresh independent held-out evaluation sets (v2+).
- Real-system Stage 4 shadow-mode monitoring (requires written authorization).
- Stage 6 lab containment (requires isolated lab + written approval).
