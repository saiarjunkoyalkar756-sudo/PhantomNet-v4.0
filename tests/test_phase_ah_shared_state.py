"""Phase AH tests: shared Redis-backed runtime state, multi-instance sync, and graceful fallback."""

from __future__ import annotations

from backend_api.runtime.shared_state import SharedRuntimeState


class _FakeRedis:
    def __init__(self) -> None:
        self.hashes: dict[str, dict[str, int]] = {}
        self.kv: dict[str, str] = {}
        self.ttls: dict[str, int] = {}
        self.fail = False

    def _check(self) -> None:
        if self.fail:
            raise ConnectionError("Simulated Redis outage")

    def hincrby(self, key: str, field: str, amount: int = 1) -> int:
        self._check()
        bucket = self.hashes.setdefault(key, {})
        bucket[field] = bucket.get(field, 0) + int(amount)
        return bucket[field]

    def hgetall(self, key: str) -> dict[str, int]:
        self._check()
        return dict(self.hashes.get(key, {}))

    def get(self, key: str):
        self._check()
        return self.kv.get(key)

    def set(self, key: str, value: str, ex: int | None = None):
        self._check()
        self.kv[key] = value
        if ex is not None:
            self.ttls[key] = ex
        return True

    def expire(self, key: str, seconds: int):
        self._check()
        self.ttls[key] = seconds
        return True


def test_shared_state_syncs_across_two_instances_and_degrades_safely():
    redis = _FakeRedis()
    replica_a = SharedRuntimeState(redis_client=redis, metrics_ttl_sec=600, circuit_ttl_sec=120)
    replica_b = SharedRuntimeState(redis_client=redis, metrics_ttl_sec=600, circuit_ttl_sec=120)

    assert replica_a.backend_mode() == "redis_shared"
    replica_a.inc_metric("tasks", "completed", 2)
    replica_b.inc_metric("tasks", "completed", 3)
    assert replica_a.get_metrics("tasks") == {"completed": 5}
    assert replica_b.get_metrics("tasks") == {"completed": 5}

    replica_a.set_circuit_state("openai", {"status": "open", "failures": 3}, ttl_sec=60)
    assert replica_b.get_circuit_state("openai") == {"status": "open", "failures": 3}

    # Simulated Redis outage falls back cleanly without raising
    redis.fail = True
    replica_a.inc_metric("tasks", "failed", 1)
    assert replica_a.backend_mode() == "process_local_fallback"
    assert replica_a.get_metrics("tasks") == {"failed": 1}

    replica_a.set_circuit_state("gemini", {"status": "half_open"}, ttl_sec=60)
    assert replica_a.get_circuit_state("gemini") == {"status": "half_open"}

    # Redis recovery resumes shared coordination
    redis.fail = False
    assert replica_a.get_metrics("tasks") == {"completed": 5}
    assert replica_a.backend_mode() == "redis_shared"
