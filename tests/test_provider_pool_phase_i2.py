"""Phase I2 tests: ordered provider failover pool, circuit breaker, secret safety & concurrency."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from backend_api.gateway_service.llm_client import LlmCallResult
from backend_api.gateway_service.provider_pool import ProviderFailoverPool, ProviderProfile


class _FakeClient:
    def __init__(self, responses: list[LlmCallResult]):
        self._responses = list(responses)
        self.calls = 0

    def complete_chat(self, *, system_prompt, messages, temperature=0.2, max_tokens=512):
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def test_primary_success_no_fallback():
    clients = {
        "primary": _FakeClient([LlmCallResult(ok=True, provider="openai", model="gpt-4o-mini", text="hi", latency_ms=12)]),
        "backup": _FakeClient([LlmCallResult(ok=True, provider="gemini", model="gemini-2.0-flash", text="backup")]),
    }
    pool = ProviderFailoverPool(
        [ProviderProfile("primary", "openai", "gpt-4o-mini"), ProviderProfile("backup", "gemini", "gemini-2.0-flash")],
        client_factory=lambda p: clients[p.name],
    )
    out = pool.execute_chat(system_prompt="s", messages=[{"role": "user", "content": "hi"}])
    assert out.result.ok is True
    assert out.profile_used == "primary"
    assert out.provider_used == "openai"
    assert out.fallback_used is False
    assert out.fallback_reason is None
    assert clients["backup"].calls == 0


def test_fallback_on_429_500_and_timeout():
    for code in ("rate_limited", "provider_error", "timeout"):
        clients = {
            "primary": _FakeClient([LlmCallResult(ok=False, provider="openai", model="m1", error_code=code, error_message=f"err {code}")]),
            "backup": _FakeClient([LlmCallResult(ok=True, provider="ollama", model="llama3", text="ok")]),
        }
        pool = ProviderFailoverPool(
            [ProviderProfile("primary", "openai", "m1"), ProviderProfile("backup", "ollama", "llama3")],
            client_factory=lambda p: clients[p.name],
        )
        out = pool.execute_chat(system_prompt="s", messages=[{"role": "user", "content": "hi"}])
        assert out.result.ok is True
        assert out.profile_used == "backup"
        assert out.provider_used == "ollama"
        assert out.fallback_used is True
        assert out.fallback_reason == f"primary:{code}"


def test_all_providers_fail_scrubs_secrets():
    clients = {
        "primary": _FakeClient([LlmCallResult(ok=False, provider="openai", model="m1", error_code="provider_error", error_message="bad key sk-1234567890abcdef1234")]),
        "backup": _FakeClient([LlmCallResult(ok=False, provider="gemini", model="g1", error_code="rate_limited", error_message="quota hit")]),
    }
    pool = ProviderFailoverPool(
        [ProviderProfile("primary", "openai", "m1"), ProviderProfile("backup", "gemini", "g1")],
        client_factory=lambda p: clients[p.name],
    )
    out = pool.execute_chat(system_prompt="s", messages=[{"role": "user", "content": "hi"}])
    assert out.result.ok is False
    assert out.profile_used is None
    assert out.fallback_used is True
    assert "sk-1234567890" not in str(out.attempts)
    assert "sk-1234567890" not in str(pool.get_health_snapshot())


def test_circuit_breaker_open_half_open_and_recovery():
    now = [100.0]
    primary_client = _FakeClient([
        LlmCallResult(ok=False, provider="openai", model="m1", error_code="provider_error", error_message="down"),
        LlmCallResult(ok=False, provider="openai", model="m1", error_code="provider_error", error_message="down"),
        LlmCallResult(ok=True, provider="openai", model="m1", text="recovered"),
    ])
    backup_client = _FakeClient([LlmCallResult(ok=True, provider="ollama", model="llama3", text="backup")])
    pool = ProviderFailoverPool(
        [ProviderProfile("primary", "openai", "m1"), ProviderProfile("backup", "ollama", "llama3")],
        failure_threshold=2,
        cooldown_sec=30.0,
        client_factory=lambda p: primary_client if p.name == "primary" else backup_client,
        clock=lambda: now[0],
    )

    # First two failures trip the breaker to OPEN
    pool.execute_chat(system_prompt="s", messages=[])
    pool.execute_chat(system_prompt="s", messages=[])
    snap = {s["name"]: s for s in pool.get_health_snapshot()}
    assert snap["primary"]["state"] == "open"

    # During cooldown, primary is skipped immediately (calls stay at 2)
    out_skip = pool.execute_chat(system_prompt="s", messages=[])
    assert out_skip.profile_used == "backup"
    assert primary_client.calls == 2
    assert out_skip.attempts[0].skipped_reason == "circuit_open(provider_error)"

    # After cooldown elapses, probe transitions HALF_OPEN -> CLOSED on success
    now[0] += 31.0
    out_rec = pool.execute_chat(system_prompt="s", messages=[])
    assert out_rec.profile_used == "primary"
    assert out_rec.fallback_used is False
    snap2 = {s["name"]: s for s in pool.get_health_snapshot()}
    assert snap2["primary"]["state"] == "closed"
    assert snap2["primary"]["consecutive_failures"] == 0


def test_concurrent_requests_thread_safe():
    clients = {
        "primary": _FakeClient([LlmCallResult(ok=False, provider="openai", model="m1", error_code="rate_limited", error_message="429")]),
        "backup": _FakeClient([LlmCallResult(ok=True, provider="ollama", model="llama3", text="ok")]),
    }
    pool = ProviderFailoverPool(
        [ProviderProfile("primary", "openai", "m1"), ProviderProfile("backup", "ollama", "llama3")],
        failure_threshold=3,
        cooldown_sec=60.0,
        client_factory=lambda p: clients[p.name],
    )
    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(lambda _: pool.execute_chat(system_prompt="s", messages=[]), range(12)))
    assert all(r.result.ok is True and r.profile_used == "backup" for r in results)
    snap = {s["name"]: s for s in pool.get_health_snapshot()}
    assert snap["primary"]["state"] == "open"
    assert snap["backup"]["total_successes"] == 12


def test_non_retryable_error_does_not_fallback_or_trip_breaker():
    for code in ("invalid_credentials", "invalid_response", "unsupported_provider"):
        clients = {
            "primary": _FakeClient([LlmCallResult(ok=False, provider="openai", model="m1", error_code=code, error_message=f"err {code} Bearer secret-tok-123456")]),
            "backup": _FakeClient([LlmCallResult(ok=True, provider="ollama", model="llama3", text="should-not-run")]),
        }
        pool = ProviderFailoverPool(
            [ProviderProfile("primary", "openai", "m1"), ProviderProfile("backup", "ollama", "llama3")],
            failure_threshold=1,
            client_factory=lambda p: clients[p.name],
        )
        out = pool.execute_chat(system_prompt="s", messages=[{"role": "user", "content": "hi"}])
        assert out.result.ok is False
        assert out.result.error_code == code
        assert out.fallback_used is False
        assert out.fallback_reason is None
        assert clients["backup"].calls == 0
        assert "secret-tok-123456" not in (out.result.error_message or "")
        snap = {s["name"]: s for s in pool.get_health_snapshot()}
        assert snap["primary"]["state"] == "closed"
        assert snap["primary"]["total_failures"] == 0


def test_half_open_probe_failure_reopens_circuit():
    now = [200.0]
    primary_client = _FakeClient([
        LlmCallResult(ok=False, provider="openai", model="m1", error_code="timeout", error_message="timed out"),
    ])
    backup_client = _FakeClient([LlmCallResult(ok=True, provider="ollama", model="llama3", text="backup")])
    pool = ProviderFailoverPool(
        [ProviderProfile("primary", "openai", "m1"), ProviderProfile("backup", "ollama", "llama3")],
        failure_threshold=1,
        cooldown_sec=30.0,
        client_factory=lambda p: primary_client if p.name == "primary" else backup_client,
        clock=lambda: now[0],
    )

    pool.execute_chat(system_prompt="s", messages=[])
    assert {s["name"]: s for s in pool.get_health_snapshot()}["primary"]["state"] == "open"
    assert primary_client.calls == 1

    # Advance past cooldown -> half-open probe runs and fails -> re-opens
    now[0] += 31.0
    out = pool.execute_chat(system_prompt="s", messages=[])
    assert out.profile_used == "backup"
    assert primary_client.calls == 2
    assert {s["name"]: s for s in pool.get_health_snapshot()}["primary"]["state"] == "open"

    # Immediately after re-opening, primary is skipped again
    out2 = pool.execute_chat(system_prompt="s", messages=[])
    assert out2.profile_used == "backup"
    assert primary_client.calls == 2
    assert out2.attempts[0].skipped_reason == "circuit_open(timeout)"
