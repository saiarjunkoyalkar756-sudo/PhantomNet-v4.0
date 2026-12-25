# PhantomNet V0.3 — Evaluation Methodology

- **Scope:** Strictly offline evaluation over synthetic or sanitized exported logs. Zero live scanning, zero real-world enforcement.
- **Formal Definitions (committed in `1f044d2`):**
  - **Miss:** Expected incident absent, or wrong `label`, `severity`, or `compromise_suspected` flag.
  - **False positive:** Incident emitted where none is expected, or benign/unrelated events merged into an attack.
  - **Unsupported claim:** Any claim in final accepted output not established by its cited events (including model-written explanations). QA-rejected claims are reported separately.
  - **Crash / skip:** Counts as a failure.
- **Separation of Datasets:** Development unit tests (`tests/test_ssh_detection_phase2.py`, `tests/test_stage5_detection_expansion.py`), retired held-out v1 (`tests/fixtures/ssh_heldout_set.json`, SHA-256 `B2DD257EE9F81F2D5A7D969AC2987993EB83714B85ABACD999A42B9411B74525`), and synthetic smoke benchmark (`scripts/benchmark_v03_offline.py`) are strictly separate.
- **Calibration & Limitations:** Confidence calibration requires large independently labelled real-world datasets and is **not yet supported** by small synthetic sets. No synthetic metric is claimed as real-world detection accuracy.
