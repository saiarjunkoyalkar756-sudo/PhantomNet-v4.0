# PhantomNet V0.3 — Product Gap Analysis

| Area | Status | Notes |
| --- | --- | --- |
| SSH detection & HMAC account tokens | **Implemented & Tested** | `ssh_detection.py`, `authlog_to_replay_jsonl.py` |
| Web, scan, exfil, attack-chain rules | **Implemented & Tested** | `intrusion_detectors.py`, `POST /intrusion/analyze` |
| Windows `pfirewall.log` converter | **Implemented & Tested** | `scripts/pfirewall_to_replay_jsonl.py` |
| SSH Incident API + Dashboard Panel | **Implemented & Tested (local)** | `b04bbed`, `<SshIncidentsPanel />` (not yet deployed to VPS) |
| Pinned Audit Checkpoints + LLM Cap | **Implemented & Tested** | `checkpoint.py`, `integrity.py`, `ai_defence_engine.py` |
| Shadow-Mode Ingestor + Auth Guard | **Implemented & Tested (offline)** | `shadow_ingestor.py` (blocked on written auth file for real logs) |
| Independent Held-Out Sets (v2+) | **Not Yet Provided** | Waiting on owner |
| Real-Model Single vs Multi-Agent Benchmark | **Not Run Locally** | No local LLM API key set |
| Linux-Only Test Suite | **Blocked (Windows Host)** | 7 Windows-only failures + 3 uncollectable files |
| Live Packet Capture / Auto Blocking | **Not Implemented / Disabled by Design** | `enforcement_enabled=false`, 4 live adapters disabled |
| External KMS/Vault & Off-Host S3 Object Lock | **Not Authorized / Pending Ops** | Local adapters exist; external accounts not connected |
