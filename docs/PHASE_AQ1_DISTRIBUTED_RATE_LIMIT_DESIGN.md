# PhantomNet Phase AQ-1 — Distributed Rate-Limiting Design

**Status:** Design & specification only — **NOT implemented in runtime code yet**.
**Baseline:** `feat/platform-v0.2-polish` at `b3ceb32aa18043528227ce418a7a08f722e31cc8`

## 1. Existing Implementation
- `backend_api/gateway_service/main.py:234-246`:
  ```python
  limiter = Limiter(key_func=get_remote_address)
  app.state.limiter = limiter
  ```
- SlowAPI defaults to **process-local in-memory storage** when `storage_uri` is omitted.
- **Conflict:** Behind `N` API replicas, each replica maintains an independent counter, effectively allowing `N × limit` requests.
- **Reusable foundation:** Optional `REDIS_URL` is already parsed in `gateway_startup` (`backend_api/gateway_service/main.py`) with `socket_connect_timeout=2`, `socket_timeout=2`, and zero secret logging.

## 2. Target Architecture
- **Storage backend:** Configure SlowAPI `Limiter` with `storage_uri=REDIS_URL` (via `limits` Redis storage) and explicit key prefix `phantomnet:v1:rl:`.
- **Keying strategy:**
  - Unauthenticated routes: hashed client IP (`sha256(ip)[:16]`) behind trusted proxy headers (`X-Forwarded-For` parsed only when `TRUSTED_PROXY_COUNT > 0`).
  - Authenticated routes: composite key `tenant:<tenant_id>:user:<user_id>` (prevents NAT noisy-neighbor collisions and cross-tenant counter leakage).
- **Failure behavior (explicit, never silent):**
  - `development` / `testing`: fall back to process-local memory when `REDIS_URL` is unset, emitting `rate_limit_mode=process_local_fallback`.
  - `production` / `staging`: fail startup cleanly or alert loudly if `REDIS_URL` is missing (configurable via `PHANTOMNET_RATE_LIMIT_FAIL_MODE=closed|local_warn`, never silently presenting local limiting as distributed).
- **Observability:** Emit bounded-label Prometheus counter `phantomnet_rate_limit_events_total{outcome="allowed|limited|backend_error"}` and expose `rate_limit_mode` in diagnostic health metadata without logging `REDIS_URL` or client IPs.
- **Shutdown:** Dispose Redis client cleanly during `gateway_shutdown`.

## 3. Unresolved Decisions (Owner Sign-Off Required Before Implementation)
1. Default `PHANTOMNET_RATE_LIMIT_FAIL_MODE` in `production` (`closed` vs `local_warn`).
2. `TRUSTED_PROXY_COUNT` / reverse-proxy topology for client IP extraction.
3. Exact per-route quotas (auth login vs general platform API vs evaluation runs).
