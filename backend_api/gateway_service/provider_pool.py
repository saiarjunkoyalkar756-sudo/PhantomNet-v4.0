"""Phase I2: Declarative ordered LLM provider pool with circuit breaker and safe failover.

Reuses `LlmProviderClient`, `LlmCallResult`, and `scrub_sensitive_text`.
Never hides provider failures, never fabricates usage, and never exposes API keys.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from backend_api.gateway_service.llm_client import (
    LlmCallResult,
    LlmProviderClient,
    scrub_sensitive_text,
)
from backend_api.runtime.observability import runtime_metrics

CircuitState = Literal["closed", "open", "half_open"]

RETRYABLE_ERROR_CODES = frozenset(
    {"rate_limited", "provider_error", "timeout", "network_error", "model_unavailable"}
)


@dataclass(frozen=True)
class ProviderProfile:
    """Declarative profile describing one LLM endpoint in an ordered failover chain."""

    name: str
    provider: str
    model: str = ""
    api_key: str | None = None
    ollama_url: str | None = None
    timeout: float = 12.0


@dataclass
class _CircuitBreakerState:
    state: CircuitState = "closed"
    consecutive_failures: int = 0
    opened_at: float | None = None
    probe_in_flight: bool = False
    last_error_code: str | None = None
    last_error_message: str | None = None
    total_successes: int = 0
    total_failures: int = 0


@dataclass(frozen=True)
class ProviderAttempt:
    profile: str
    provider: str | None
    model: str | None
    ok: bool
    skipped_reason: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    latency_ms: int = 0


@dataclass(frozen=True)
class PooledLlmResult:
    """Execution outcome including explicit `provider_used` and `fallback_reason` metadata."""

    result: LlmCallResult
    profile_used: str | None
    provider_used: str | None
    model_used: str | None
    fallback_used: bool
    fallback_reason: str | None
    attempts: list[ProviderAttempt] = field(default_factory=list)


class ProviderFailoverPool:
    """Thread-safe ordered provider failover pool with closed/open/half_open circuit breaker."""

    def __init__(
        self,
        profiles: list[ProviderProfile],
        *,
        failure_threshold: int = 3,
        cooldown_sec: float = 30.0,
        client_factory: Callable[[ProviderProfile], Any] | None = None,
        clock: Callable[[], float] | None = None,
        shared_state: Any | None = None,
    ) -> None:
        self._profiles = list(profiles)
        self._failure_threshold = max(1, int(failure_threshold))
        self._cooldown_sec = max(0.0, float(cooldown_sec))
        self._client_factory = client_factory or self._default_client_factory
        self._clock = clock or time.monotonic
        self._shared_state = shared_state
        self._lock = threading.Lock()
        self._breakers: dict[str, _CircuitBreakerState] = {
            p.name: _CircuitBreakerState() for p in self._profiles
        }

    def state_mode(self) -> str:
        if self._shared_state is None:
            return "process_local_fallback"
        return str(self._shared_state.backend_mode())

    def _publish_breaker(self, name: str, br: _CircuitBreakerState) -> None:
        if self._shared_state is None:
            return
        opened_epoch = None
        if br.opened_at is not None:
            opened_epoch = time.time() - max(0.0, self._clock() - br.opened_at)
        ttl = max(30, int(self._cooldown_sec * 4) or 120)
        self._shared_state.set_circuit_state(
            name,
            {
                "state": br.state,
                "consecutive_failures": br.consecutive_failures,
                "total_successes": br.total_successes,
                "total_failures": br.total_failures,
                "last_error_code": br.last_error_code,
                "last_error_message": br.last_error_message,
                "opened_at_epoch": opened_epoch,
                "updated_at_epoch": time.time(),
            },
            ttl_sec=ttl,
        )

    def _sync_from_shared(self, name: str, br: _CircuitBreakerState) -> None:
        if self._shared_state is None:
            return
        remote = self._shared_state.get_circuit_state(name)
        if not isinstance(remote, dict):
            return
        br.state = str(remote.get("state") or br.state)
        br.consecutive_failures = int(remote.get("consecutive_failures", br.consecutive_failures))
        br.total_successes = max(br.total_successes, int(remote.get("total_successes", 0)))
        br.total_failures = max(br.total_failures, int(remote.get("total_failures", 0)))
        br.last_error_code = remote.get("last_error_code")
        br.last_error_message = remote.get("last_error_message")
        opened_epoch = remote.get("opened_at_epoch")
        if opened_epoch is not None:
            elapsed = max(0.0, time.time() - float(opened_epoch))
            br.opened_at = self._clock() - elapsed
        else:
            br.opened_at = None

    @staticmethod
    def _default_client_factory(profile: ProviderProfile) -> LlmProviderClient:
        return LlmProviderClient(
            provider=profile.provider,
            api_key=profile.api_key,
            model=profile.model,
            ollama_url=profile.ollama_url,
            timeout=profile.timeout,
        )

    def _allow_request(self, name: str) -> tuple[bool, str | None]:
        with self._lock:
            br = self._breakers.setdefault(name, _CircuitBreakerState())
            self._sync_from_shared(name, br)
            if br.state == "open":
                elapsed = self._clock() - (br.opened_at or 0.0)
                if elapsed >= self._cooldown_sec:
                    br.state = "half_open"
                    br.probe_in_flight = True
                    self._publish_breaker(name, br)
                    return True, None
                return False, f"circuit_open({br.last_error_code or 'unavailable'})"
            if br.state == "half_open":
                if br.probe_in_flight:
                    return False, "circuit_half_open"
                br.probe_in_flight = True
                return True, None
            return True, None

    def _record_success(self, name: str) -> None:
        with self._lock:
            br = self._breakers.setdefault(name, _CircuitBreakerState())
            br.state = "closed"
            br.consecutive_failures = 0
            br.opened_at = None
            br.probe_in_flight = False
            br.total_successes += 1
            self._publish_breaker(name, br)

    def _record_failure(self, name: str, error_code: str | None, error_message: str | None) -> None:
        safe_msg = scrub_sensitive_text(error_message or "")[:240] or None
        with self._lock:
            br = self._breakers.setdefault(name, _CircuitBreakerState())
            br.total_failures += 1
            br.consecutive_failures += 1
            br.last_error_code = error_code or "provider_error"
            br.last_error_message = safe_msg
            was_half_open = br.state == "half_open"
            br.probe_in_flight = False
            if was_half_open or br.consecutive_failures >= self._failure_threshold:
                br.state = "open"
                br.opened_at = self._clock()
            self._publish_breaker(name, br)

    def _release_probe(self, name: str) -> None:
        """Clear an in-flight half-open probe flag after a non-retryable error."""
        with self._lock:
            br = self._breakers.get(name)
            if br is not None and br.state == "half_open":
                br.probe_in_flight = False

    def get_health_snapshot(self) -> list[dict[str, Any]]:
        """Secret-free health snapshot for all configured provider profiles."""
        with self._lock:
            snap: list[dict[str, Any]] = []
            for profile in self._profiles:
                br = self._breakers.get(profile.name, _CircuitBreakerState())
                snap.append(
                    {
                        "name": profile.name,
                        "provider": profile.provider,
                        "model": profile.model,
                        "state": br.state,
                        "consecutive_failures": br.consecutive_failures,
                        "total_successes": br.total_successes,
                        "total_failures": br.total_failures,
                        "last_error_code": br.last_error_code,
                        "last_error_message": br.last_error_message,
                    }
                )
            return snap

    def execute_chat(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> PooledLlmResult:
        """Execute a chat call across ordered profiles with circuit-breaker failover."""
        attempts: list[ProviderAttempt] = []
        fallback_reason: str | None = None
        last_result: LlmCallResult | None = None

        for idx, profile in enumerate(self._profiles):
            allowed, skip_reason = self._allow_request(profile.name)
            if not allowed:
                attempts.append(
                    ProviderAttempt(
                        profile=profile.name,
                        provider=profile.provider,
                        model=profile.model,
                        ok=False,
                        skipped_reason=skip_reason,
                        error_code="circuit_open",
                        error_message=f"Profile '{profile.name}' skipped: {skip_reason}.",
                    )
                )
                if fallback_reason is None:
                    fallback_reason = skip_reason
                continue

            client = self._client_factory(profile)
            try:
                res: LlmCallResult = client.complete_chat(
                    system_prompt=system_prompt,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            except Exception as exc:
                safe_err = scrub_sensitive_text(f"{type(exc).__name__}: {exc}")[:240]
                res = LlmCallResult(
                    ok=False,
                    provider=profile.provider,
                    model=profile.model,
                    error_code="provider_error",
                    error_message=safe_err,
                )

            last_result = res
            if res.ok:
                self._record_success(profile.name)
                used_fallback = idx > 0 or fallback_reason is not None
                runtime_metrics.inc_provider_call(res.provider or profile.provider, "fallback" if used_fallback else "ok")
                attempts.append(
                    ProviderAttempt(
                        profile=profile.name,
                        provider=res.provider,
                        model=res.model,
                        ok=True,
                        latency_ms=res.latency_ms,
                    )
                )
                return PooledLlmResult(
                    result=res,
                    profile_used=profile.name,
                    provider_used=res.provider,
                    model_used=res.model,
                    fallback_used=idx > 0 or fallback_reason is not None,
                    fallback_reason=fallback_reason if (idx > 0 or fallback_reason is not None) else None,
                    attempts=attempts,
                )

            safe_msg = scrub_sensitive_text(res.error_message or "")[:240] or None
            runtime_metrics.inc_provider_call(res.provider or profile.provider, "error")
            is_retryable = res.error_code in RETRYABLE_ERROR_CODES
            attempts.append(
                ProviderAttempt(
                    profile=profile.name,
                    provider=res.provider or profile.provider,
                    model=res.model or profile.model,
                    ok=False,
                    error_code=res.error_code,
                    error_message=safe_msg,
                    latency_ms=res.latency_ms,
                )
            )
            if not is_retryable:
                self._release_probe(profile.name)
                scrubbed_final = LlmCallResult(
                    ok=False,
                    provider=res.provider or profile.provider,
                    model=res.model or profile.model,
                    latency_ms=res.latency_ms,
                    error_code=res.error_code,
                    error_message=safe_msg,
                )
                return PooledLlmResult(
                    result=scrubbed_final,
                    profile_used=None,
                    provider_used=None,
                    model_used=None,
                    fallback_used=fallback_reason is not None,
                    fallback_reason=fallback_reason,
                    attempts=attempts,
                )

            self._record_failure(profile.name, res.error_code, safe_msg)
            if fallback_reason is None:
                fallback_reason = f"{profile.name}:{res.error_code or 'provider_error'}"

        final = last_result or LlmCallResult(
            ok=False,
            provider=None,
            model=None,
            error_code="all_providers_unavailable",
            error_message="All configured LLM provider profiles are unavailable or open.",
        )
        if final.error_message:
            final = LlmCallResult(
                ok=False,
                provider=final.provider,
                model=final.model,
                latency_ms=final.latency_ms,
                error_code=final.error_code,
                error_message=scrub_sensitive_text(final.error_message),
            )
        return PooledLlmResult(
            result=final,
            profile_used=None,
            provider_used=None,
            model_used=None,
            fallback_used=len(attempts) > 1,
            fallback_reason=fallback_reason,
            attempts=attempts,
        )


_SINGLETON_LOCK = threading.Lock()
_ENV_POOL_SINGLETON: ProviderFailoverPool | None = None
_ENV_POOL_SIGNATURE: tuple[str, ...] | None = None


def build_provider_pool_from_env(
    env: dict[str, str] | None = None,
    *,
    client_factory: Callable[[ProviderProfile], Any] | None = None,
    use_singleton: bool = False,
) -> ProviderFailoverPool | None:
    """Build an ordered `ProviderFailoverPool` from environment configuration.

    Returns `None` when no primary provider is configured (zero network calls,
    zero fabricated providers). Reuses a process-wide singleton when
    `use_singleton=True` and the env configuration signature is unchanged.
    """
    import os

    global _ENV_POOL_SINGLETON, _ENV_POOL_SIGNATURE
    source = os.environ if env is None else env

    p_prov = source.get("PHANTOMNET_AI_PROVIDER", "").strip().lower()
    if not p_prov:
        return None
    p_model = source.get("PHANTOMNET_AI_MODEL", "").strip()
    p_key = source.get("PHANTOMNET_AI_API_KEY", "").strip() or None
    ollama_url = source.get("PHANTOMNET_OLLAMA_URL", "http://127.0.0.1:11434").strip() or None
    f_prov = source.get("PHANTOMNET_AI_FALLBACK_PROVIDER", "").strip().lower()
    f_model = source.get("PHANTOMNET_AI_FALLBACK_MODEL", "").strip()
    f_key = source.get("PHANTOMNET_AI_FALLBACK_API_KEY", "").strip() or p_key

    profiles = [
        ProviderProfile(
            name="primary",
            provider=p_prov,
            model=p_model,
            api_key=p_key,
            ollama_url=ollama_url,
        )
    ]
    if f_prov and f_prov != p_prov:
        profiles.append(
            ProviderProfile(
                name="fallback",
                provider=f_prov,
                model=f_model,
                api_key=f_key,
                ollama_url=ollama_url,
            )
        )

    sig = (p_prov, p_model, bool(p_key).__str__(), f_prov, f_model, bool(f_key).__str__(), ollama_url or "")
    if use_singleton and client_factory is None:
        with _SINGLETON_LOCK:
            if _ENV_POOL_SINGLETON is not None and _ENV_POOL_SIGNATURE == sig:
                return _ENV_POOL_SINGLETON
            pool = ProviderFailoverPool(profiles)
            _ENV_POOL_SINGLETON = pool
            _ENV_POOL_SIGNATURE = sig
            return pool

    return ProviderFailoverPool(profiles, client_factory=client_factory)
