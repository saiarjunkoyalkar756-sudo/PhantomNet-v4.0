# PhantomNet V0.4.2 — Cross-Domain Evaluation

Multi-domain synthetic scenario executed in `tests/test_v042_integration_acceptance.py`:
- **Firewall scan** (`9` distinct ports on `srv-v42`) → `reconnaissance`
- **SSH brute-force + accepted login** (`5` failures + `1` accept) → `credential_access`
- **nginx web exploit indicator** (`/../../etc/passwd`, `404`) → `initial_access_web`
- **Zeek DNS NXDOMAIN query** → analyzed by `dns_intelligence`

Result:
- All 3 intrusion stages correlated into **one** `attack_chain_correlated` chain citing exact event IDs.
- All 9 agents executed cleanly (`agent_count=9`, `agent_handoffs=5`).
- No multi-agent vs. single-agent real-LLM superiority claim is made (no local LLM key configured).
