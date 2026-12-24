# Provider Failover Pool & Circuit Breaker (Phase I2)

> **Status:** Implemented in `backend_api/gateway_service/provider_pool.py` (zero database migrations).

## Behavior
- Accepts an ordered list of `ProviderProfile` entries (`primary` → `backup` → …).
- Per-profile thread-safe circuit breaker states: `closed` → `open` (after `failure_threshold` retryable failures) → `half_open` (after `cooldown_sec`) → `closed` (on probe success) or back to `open` (on probe failure).
- Retryable codes (`rate_limited`, `provider_error`, `timeout`, `network_error`, `model_unavailable`) record a failure on the profile's circuit breaker and fall through to the next profile.
- Non-retryable codes (`invalid_credentials`, `invalid_response`, `not_configured`, `unsupported_provider`, `missing_api_key`, `missing_ollama_url`) fail fast without tripping the circuit breaker or triggering inappropriate fallback.
- Only one probe request is admitted while a profile is in `half_open`; concurrent callers skip with `circuit_half_open` until the probe settles.
- Every `PooledLlmResult` records `profile_used`, `provider_used`, `model_used`, `fallback_used`, `fallback_reason`, and full per-profile `attempts[]`.
- All error messages and health snapshots pass through `scrub_sensitive_text(...)` so API keys are never exposed.

## Limitations
- Circuit breaker state is in-process (per Python worker process); shared cross-replica circuit state can be added later via Redis if multi-replica coordination requires it.
- Does not yet wire automatic pool switching into Studio UI forms (Phase I2 focuses on the reusable backend reliability primitive).
