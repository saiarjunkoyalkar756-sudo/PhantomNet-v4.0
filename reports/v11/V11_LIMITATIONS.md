# PhantomNet V1.1 — Limitations

- Offline synthetic/replay scope only; no live telemetry, packet capture, probing, scanning, or real-world containment.
- No real-LLM benchmark executed (no local LLM key configured; no mock substituted).
- `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`.
- Live EC2 VPS deployment & browser verification remain pending explicit owner approval.
- Linux-only test files remain environmental on Windows (`fcntl`, `docker.errors`, `.sh` preflight, `os.geteuid`).
