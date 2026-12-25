# PhantomNet V0.7 — Limitations

1. **Synthetic offline evaluation only:** The 14-scenario `v07-independent-synthetic-eval-v1` benchmark (`n=14`) validates decision-quality gating and explainability logic on synthetic fixtures. It does **not** measure real-world attack detection accuracy, evasion resistance, or production precision/recall.
2. **No real-LLM evaluation:** No local LLM API key is configured; V0.7 validates deterministic rules and multi-agent orchestration without substituting mocks for real-LLM benchmarks.
3. **No live telemetry or active response:** Live ingestion, packet capture, scanning, blocking, endpoint isolation, and all 4 live adapters/transports remain disabled by design.
4. **Windows test environment:** Previously documented Linux-only environmental items (`fcntl`, `docker.errors`, `.sh` preflight, `os.geteuid`) remain unverified on Windows and require a Linux host/CI run.
5. **No VPS deployment:** Local commits on `feat/platform-v0.2-polish` have not been pushed or deployed to the EC2 VPS.
6. **External owner-gated steps:** Written authorization JSON is required before Stage 4 real-system shadow-mode monitoring; written lab approval is required before Stage 6 live containment.
