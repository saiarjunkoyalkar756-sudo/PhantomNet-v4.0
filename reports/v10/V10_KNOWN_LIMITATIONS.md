# PhantomNet V1.0 RC — Known Limitations

1. **Offline synthetic scope only:** All detection and decision-quality metrics come from synthetic/offline replay datasets (`n=14` V0.7 eval, `n=8` V0.5 eval). No claim of real-world cyber-attack detection accuracy or operational prevention is made.
2. **No real-LLM benchmark executed:** No local LLM API key is configured; deterministic orchestration is validated without substituting mocks for real-LLM evaluations.
3. **Live enforcement & telemetry disabled by design:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`. All 4 live adapters/transports remain disabled.
4. **Windows-only test environment gaps:** Linux-only test files (`fcntl`, `docker.errors`, `.sh` preflight, `os.geteuid`) require a Linux CI host for full collection and execution.
5. **EC2 VPS deployment pending:** Commits on `feat/platform-v0.2-polish` remain local only and require explicit owner approval before pushing, deploying, or browser-verifying on the VPS.
6. **Owner-gated future stages:** Written authorization JSON is required for Stage 4 real-system shadow-mode monitoring; written lab approval is required for Stage 6 temporary IP blocking.
