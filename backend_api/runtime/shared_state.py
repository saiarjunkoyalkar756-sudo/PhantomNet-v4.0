"""Phase AH: Optional Redis-Backed Shared Runtime State (Metrics & Circuit Breakers).

Provides multi-replica coordination with explicit key namespaces, TTLs, and
automatic graceful fallback to process-local state when Redis is unconfigured
or unavailable. Zero mandatory external dependencies for single-node setups.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Protocol


METRICS_NAMESPACE = "phantomnet:v1:metrics"
CIRCUIT_NAMESPACE = "phantomnet:v1:cb"


class RedisLike(Protocol):
    def hincrby(self, key: str, field: str, amount: int = 1) -> int: ...
    def hgetall(self, key: str) -> dict[Any, Any]: ...
    def get(self, key: str) -> Any: ...
    def set(self, key: str, value: str, ex: int | None = None) -> Any: ...
    def expire(self, key: str, seconds: int) -> Any: ...


class SharedRuntimeState:
    """Thread-safe shared metrics and circuit-breaker store with Redis fallback."""

    def __init__(
        self,
        redis_client: RedisLike | None = None,
        *,
        metrics_ttl_sec: int = 3600,
        circuit_ttl_sec: int = 300,
    ) -> None:
        self._redis = redis_client
        self._metrics_ttl_sec = max(60, int(metrics_ttl_sec))
        self._circuit_ttl_sec = max(30, int(circuit_ttl_sec))
        self._lock = threading.Lock()
        self._local_counters: dict[str, dict[str, int]] = {}
        self._local_circuits: dict[str, tuple[float, dict[str, Any]]] = {}
        self.degraded_to_local = redis_client is None

    def backend_mode(self) -> str:
        if self._redis is None or self.degraded_to_local:
            return "process_local_fallback"
        return "redis_shared"

    # ---- Metrics (monotonic counter aggregation semantics) ----

    def inc_metric(self, group: str, label: str, amount: int = 1) -> None:
        ns_key = f"{METRICS_NAMESPACE}:{group}"
        if self._redis is not None:
            try:
                self._redis.hincrby(ns_key, label, int(amount))
                self._redis.expire(ns_key, self._metrics_ttl_sec)
                self.degraded_to_local = False
                return
            except Exception:
                self.degraded_to_local = True
        with self._lock:
            bucket = self._local_counters.setdefault(ns_key, {})
            bucket[label] = bucket.get(label, 0) + int(amount)

    def get_metrics(self, group: str) -> dict[str, int]:
        ns_key = f"{METRICS_NAMESPACE}:{group}"
        if self._redis is not None:
            try:
                raw = self._redis.hgetall(ns_key) or {}
                self.degraded_to_local = False
                return {
                    (k.decode() if isinstance(k, bytes) else str(k)): int(v.decode() if isinstance(v, bytes) else v)
                    for k, v in raw.items()
                }
            except Exception:
                self.degraded_to_local = True
        with self._lock:
            return dict(self._local_counters.get(ns_key, {}))

    # ---- Circuit Breakers (shared JSON state with TTL) ----

    def set_circuit_state(self, provider_key: str, state: dict[str, Any], *, ttl_sec: int | None = None) -> None:
        key = f"{CIRCUIT_NAMESPACE}:{provider_key.strip().lower()}"
        ttl = max(10, int(ttl_sec or self._circuit_ttl_sec))
        payload = json.dumps(state, sort_keys=True)
        if self._redis is not None:
            try:
                self._redis.set(key, payload, ex=ttl)
                self.degraded_to_local = False
                return
            except Exception:
                self.degraded_to_local = True
        with self._lock:
            self._local_circuits[key] = (time.monotonic() + ttl, dict(state))

    def get_circuit_state(self, provider_key: str) -> dict[str, Any] | None:
        key = f"{CIRCUIT_NAMESPACE}:{provider_key.strip().lower()}"
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                self.degraded_to_local = False
                if raw is None:
                    return None
                text = raw.decode() if isinstance(raw, bytes) else str(raw)
                return json.loads(text)
            except Exception:
                self.degraded_to_local = True
        with self._lock:
            entry = self._local_circuits.get(key)
            if entry is None:
                return None
            exp, data = entry
            if time.monotonic() >= exp:
                self._local_circuits.pop(key, None)
                return None
            return dict(data)
