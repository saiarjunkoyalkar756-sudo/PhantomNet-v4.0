# PhantomNet Demo Recording Guide (20s GIF + 5-Min Walkthrough)

> **Rule:** Use synthetic demo data only. Never expose `.env` values, real tokens, or production host IPs on screen.

## Prerequisites
1. Start the community stack with `./install.sh` (verify `PN_RESPONSE_ADAPTERS=disabled`).
2. Seed synthetic attack scenarios (read-only / simulated):
   ```bash
   python3 simulate_comprehensive_attacks.py
   python3 scripts/run_wazuh_governed_response_dry_run.py
   ```
3. Run `./scripts/capture_screenshots.sh --dry-run` to inspect the 9 target filenames in `docs/screenshots/`.

## 20-Second README GIF Shot List
1. `0–4s` — `/overview`: Unified Intelligence Banner + P1 investigation highlighted.
2. `4–9s` — `/evidence`: click an evidence row showing provenance & timestamp quality.
3. `9–14s` — `/investigations`: switch to QA Challenges & Consensus tab (risk vs. confidence separated).
4. `14–20s` — `/defence-readiness`: show approval gate failing closed without approval, then simulated approve + HMAC audit verified.

## 5-Minute Walkthrough Outline
1. **0:00–0:45** — Positioning: "ARTEX automates the attack; PhantomNet governs the defense."
2. **0:45–1:45** — One-command install (`./install.sh`) + `phantomnet-cli doctor` sanitized output.
3. **1:45–3:00** — Synthetic telemetry → detection → 9-agent investigation → QA challenge.
4. **3:00–4:15** — Governed approval gate, rollback, and HMAC-signed audit verification.
5. **4:15–5:00** — Honest scope, benchmark harnesses, and how to contribute (`docs/ISSUE_SEEDS.md`).
