"""Encrypted, write-only runtime LLM provider configuration store.

Allows operators to add, update, test, and remove LLM provider API keys from the
dashboard without storing plaintext keys on disk or returning keys in API
responses. Falls back cleanly to environment variables when no dashboard config
is stored for a provider.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

_CUSTOM_KEY_RE = re.compile(r"^custom_[a-z0-9][a-z0-9_-]{0,31}$")


def is_valid_provider_key(provider_key: str) -> bool:
    key = (provider_key or "").strip().lower()
    return key in PROVIDER_BY_KEY or bool(_CUSTOM_KEY_RE.match(key))

PROVIDER_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "provider_key": "gemini",
        "name": "Google Gemini",
        "requires_api_key": True,
        "default_model": "gemini-2.5-flash",
        "available_models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "default_base_url": None,
        "env_hint": "PHANTOMNET_AI_PROVIDER=gemini + PHANTOMNET_AI_API_KEY",
    },
    {
        "provider_key": "openai",
        "name": "OpenAI",
        "requires_api_key": True,
        "default_model": "gpt-4o-mini",
        "available_models": ["gpt-4o-mini", "gpt-4o", "o3-mini"],
        "default_base_url": "https://api.openai.com/v1",
        "env_hint": "PHANTOMNET_AI_PROVIDER=openai + PHANTOMNET_AI_API_KEY",
    },
    {
        "provider_key": "openai_compatible",
        "name": "OpenAI-Compatible (OpenRouter / DeepSeek / Groq / vLLM)",
        "requires_api_key": True,
        "default_model": "deepseek/deepseek-chat",
        "available_models": [
            "deepseek/deepseek-chat",
            "deepseek-chat",
            "llama-3.3-70b-versatile",
            "qwen/qwen-2.5-coder-32b-instruct",
        ],
        "default_base_url": "https://openrouter.ai/api/v1",
        "env_hint": "PHANTOMNET_AI_PROVIDER=openai_compatible + PHANTOMNET_AI_BASE_URL + PHANTOMNET_AI_API_KEY",
    },
    {
        "provider_key": "ollama",
        "name": "Ollama (Local)",
        "requires_api_key": False,
        "default_model": "llama3.2",
        "available_models": ["llama3.2", "qwen2.5-coder", "mistral", "deepseek-r1:8b"],
        "default_base_url": "http://127.0.0.1:11434",
        "env_hint": "PHANTOMNET_AI_PROVIDER=ollama + PHANTOMNET_OLLAMA_URL",
    },
)

PROVIDER_BY_KEY: dict[str, dict[str, Any]] = {
    p["provider_key"]: p for p in PROVIDER_CATALOG
}

_LOCK = threading.RLock()


def _store_path() -> Path:
    configured = os.getenv("PHANTOMNET_PROVIDER_CONFIG_FILE", "").strip()
    if configured:
        return Path(configured)
    home = Path.home()
    if home.exists() and os.access(home, os.W_OK):
        return home / ".phantomnet" / "provider_configs.enc"
    return Path("/app/.phantomnet/provider_configs.enc")


def _derive_fernet() -> Fernet:
    seed = (
        os.getenv("PHANTOMNET_CONFIG_KEY", "").strip()
        or os.getenv("JWT_SECRET_KEY", "").strip()
        or os.getenv("SECRET_KEY", "").strip()
        or "phantomnet-local-dev-provider-store-key"
    )
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _key_hint(api_key: str | None) -> str | None:
    if not api_key:
        return None
    cleaned = api_key.strip()
    if len(cleaned) <= 4:
        return "••••"
    return f"••••{cleaned[-4:]}"


def _read_all_unlocked() -> dict[str, Any]:
    path = _store_path()
    if not path.exists():
        return {"active_provider": None, "providers": {}}
    try:
        raw = path.read_bytes()
        if not raw:
            return {"active_provider": None, "providers": {}}
        decrypted = _derive_fernet().decrypt(raw)
        data = json.loads(decrypted.decode("utf-8"))
        if not isinstance(data, dict):
            return {"active_provider": None, "providers": {}}
        providers = data.get("providers")
        return {
            "active_provider": data.get("active_provider"),
            "providers": providers if isinstance(providers, dict) else {},
        }
    except (InvalidToken, OSError, ValueError):
        return {"active_provider": None, "providers": {}}


def _write_all_unlocked(payload: dict[str, Any]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    encrypted = _derive_fernet().encrypt(raw)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_bytes(encrypted)
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    tmp_path.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _sync_active_to_env(active_key: str | None, entry: dict[str, Any] | None) -> None:
    if not active_key or not entry:
        return
    env_provider = "openai_compatible" if active_key.startswith("custom_") else active_key
    os.environ["PHANTOMNET_AI_PROVIDER"] = env_provider
    model = (entry.get("model") or "").strip()
    if model:
        os.environ["PHANTOMNET_AI_MODEL"] = model
    api_key = (entry.get("api_key") or "").strip()
    if api_key:
        os.environ["PHANTOMNET_AI_API_KEY"] = api_key
    base_url = (entry.get("base_url") or "").strip()
    if active_key == "ollama" and base_url:
        os.environ["PHANTOMNET_OLLAMA_URL"] = base_url
    elif base_url:
        os.environ["PHANTOMNET_AI_BASE_URL"] = base_url


def apply_stored_active_provider() -> None:
    """Apply any saved dashboard active provider into process env at startup."""
    with _LOCK:
        state = _read_all_unlocked()
        active_key = state.get("active_provider")
        if active_key and active_key in state["providers"]:
            _sync_active_to_env(active_key, state["providers"][active_key])


def save_provider_config(
    provider_key: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    name: str | None = None,
    set_active: bool = False,
    enabled: bool = True,
    priority: int = 100,
    updated_by: str | None = None,
) -> dict[str, Any]:
    """Create or update encrypted provider config. Never returns raw api_key."""
    key = provider_key.strip().lower()
    is_custom = bool(_CUSTOM_KEY_RE.match(key))
    if key not in PROVIDER_BY_KEY and not is_custom:
        raise ValueError(f"Unsupported provider '{provider_key}'.")

    spec = PROVIDER_BY_KEY.get(key) or {
        "provider_key": key,
        "name": (name or key.removeprefix("custom_").replace("_", " ").title()).strip()[:80],
        "requires_api_key": True,
        "default_model": "gpt-4o-mini",
        "available_models": [],
        "default_base_url": None,
        "env_hint": "Custom OpenAI-compatible provider (saved in dashboard vault)",
    }
    with _LOCK:
        state = _read_all_unlocked()
        existing = dict(state["providers"].get(key) or {})
        if is_custom:
            existing["name"] = (name or existing.get("name") or spec["name"]).strip()[:80]

        if api_key is not None and api_key.strip():
            existing["api_key"] = api_key.strip()
        if spec["requires_api_key"] and not existing.get("api_key"):
            raise ValueError(f"API key is required for provider '{key}'.")

        cleaned_model = (model or "").strip()
        existing["model"] = cleaned_model or existing.get("model") or spec["default_model"]

        if base_url is not None:
            cleaned_url = base_url.strip().rstrip("/")
            if cleaned_url:
                existing["base_url"] = cleaned_url
            elif spec["default_base_url"]:
                existing["base_url"] = spec["default_base_url"]
        elif not existing.get("base_url") and spec["default_base_url"]:
            existing["base_url"] = spec["default_base_url"]

        existing["enabled"] = bool(enabled)
        existing["priority"] = max(1, min(1000, int(priority)))
        existing["updated_at"] = datetime.now(timezone.utc).isoformat()
        existing["updated_by"] = updated_by or "operator"

        state["providers"][key] = existing
        if set_active or not state.get("active_provider"):
            state["active_provider"] = key

        _write_all_unlocked(state)
        if state.get("active_provider") == key and existing["enabled"]:
            _sync_active_to_env(key, existing)

    return get_public_provider_status(active_only=False)


def delete_provider_config(provider_key: str) -> dict[str, Any]:
    """Remove dashboard-stored config for a provider."""
    key = provider_key.strip().lower()
    with _LOCK:
        state = _read_all_unlocked()
        state["providers"].pop(key, None)
        if state.get("active_provider") == key:
            remaining = [
                k for k, v in state["providers"].items() if v.get("enabled", True)
            ]
            state["active_provider"] = remaining[0] if remaining else None
            if state["active_provider"]:
                _sync_active_to_env(
                    state["active_provider"],
                    state["providers"][state["active_provider"]],
                )
            elif os.getenv("PHANTOMNET_AI_PROVIDER", "").strip().lower() == key:
                for env_var in (
                    "PHANTOMNET_AI_PROVIDER",
                    "PHANTOMNET_AI_API_KEY",
                    "PHANTOMNET_AI_MODEL",
                    "PHANTOMNET_AI_BASE_URL",
                ):
                    os.environ.pop(env_var, None)
        _write_all_unlocked(state)
    return get_public_provider_status(active_only=False)


def get_runtime_provider_config(provider_key: str) -> dict[str, Any]:
    """Return internal decrypted credentials for one provider (never serialize to HTTP)."""
    key = provider_key.strip().lower()
    spec = PROVIDER_BY_KEY.get(key)
    if not spec and not _CUSTOM_KEY_RE.match(key):
        return {}
    with _LOCK:
        state = _read_all_unlocked()
        stored = state["providers"].get(key)
    if stored:
        return {
            "provider_key": key,
            "runtime_provider": "openai_compatible" if key.startswith("custom_") else key,
            "api_key": stored.get("api_key") or "",
            "model": stored.get("model") or (spec["default_model"] if spec else ""),
            "base_url": stored.get("base_url") or (spec["default_base_url"] if spec else "") or "",
            "source": "dashboard",
        }
    env_provider = os.getenv("PHANTOMNET_AI_PROVIDER", "").strip().lower()
    return {
        "provider_key": key,
        "api_key": os.getenv("PHANTOMNET_AI_API_KEY", "").strip() if env_provider == key else "",
        "model": (
            os.getenv("PHANTOMNET_AI_MODEL", "").strip()
            if env_provider == key and os.getenv("PHANTOMNET_AI_MODEL", "").strip()
            else spec["default_model"]
        ),
        "base_url": (
            os.getenv("PHANTOMNET_OLLAMA_URL", "http://127.0.0.1:11434").strip()
            if key == "ollama"
            else (
                os.getenv("PHANTOMNET_AI_BASE_URL", "").strip()
                or spec["default_base_url"]
                or ""
            )
        ),
        "source": "env" if env_provider == key else None,
    }


def get_public_provider_status(*, active_only: bool = False) -> dict[str, Any]:
    """Return secret-free status across all supported LLM providers."""
    env_active = os.getenv("PHANTOMNET_AI_PROVIDER", "").strip().lower()
    env_model = os.getenv("PHANTOMNET_AI_MODEL", "").strip()
    env_api_key = os.getenv("PHANTOMNET_AI_API_KEY", "").strip()
    env_ollama_url = os.getenv("PHANTOMNET_OLLAMA_URL", "http://127.0.0.1:11434").strip()
    env_base_url = os.getenv("PHANTOMNET_AI_BASE_URL", "").strip()

    with _LOCK:
        state = _read_all_unlocked()
        stored_map = state["providers"]
        active_provider = state.get("active_provider") or env_active or None

    items: list[dict[str, Any]] = []
    for spec in PROVIDER_CATALOG:
        key = spec["provider_key"]
        stored = stored_map.get(key)
        if stored:
            has_key = bool(stored.get("api_key")) if spec["requires_api_key"] else bool(stored.get("base_url") or spec["default_base_url"])
            item = {
                "provider_key": key,
                "name": spec["name"],
                "configured": has_key,
                "active": active_provider == key,
                "enabled": bool(stored.get("enabled", True)),
                "priority": int(stored.get("priority", 100)),
                "requires_api_key": spec["requires_api_key"],
                "default_model": stored.get("model") or spec["default_model"],
                "available_models": spec["available_models"],
                "base_url": stored.get("base_url") or spec["default_base_url"],
                "source": "dashboard",
                "key_hint": _key_hint(stored.get("api_key")),
                "updated_at": stored.get("updated_at"),
                "env_hint": spec["env_hint"],
            }
        else:
            env_has_key = bool(env_api_key) if spec["requires_api_key"] else bool(env_ollama_url)
            is_env_configured = (env_active == key) and env_has_key
            item = {
                "provider_key": key,
                "name": spec["name"],
                "configured": is_env_configured,
                "active": active_provider == key,
                "enabled": True,
                "priority": 100,
                "requires_api_key": spec["requires_api_key"],
                "default_model": env_model if (env_active == key and env_model) else spec["default_model"],
                "available_models": spec["available_models"],
                "base_url": (
                    env_ollama_url
                    if key == "ollama"
                    else (env_base_url if (env_active == key and env_base_url) else spec["default_base_url"])
                ),
                "source": "env" if is_env_configured else None,
                "key_hint": _key_hint(env_api_key) if (is_env_configured and spec["requires_api_key"]) else None,
                "updated_at": None,
                "env_hint": spec["env_hint"],
            }
        if not active_only or item["active"]:
            items.append(item)

    # Append any dashboard-saved custom OpenAI-compatible providers
    for key, stored in sorted(stored_map.items()):
        if key in PROVIDER_BY_KEY or not _CUSTOM_KEY_RE.match(key):
            continue
        custom_item = {
            "provider_key": key,
            "name": stored.get("name") or key.removeprefix("custom_").replace("_", " ").title(),
            "configured": bool(stored.get("api_key")) and bool(stored.get("base_url")),
            "active": active_provider == key,
            "enabled": bool(stored.get("enabled", True)),
            "priority": int(stored.get("priority", 100)),
            "requires_api_key": True,
            "default_model": stored.get("model") or "",
            "available_models": [stored["model"]] if stored.get("model") else [],
            "base_url": stored.get("base_url") or "",
            "source": "dashboard",
            "key_hint": _key_hint(stored.get("api_key")),
            "updated_at": stored.get("updated_at"),
            "env_hint": "Custom OpenAI-compatible provider (saved in encrypted dashboard vault)",
            "is_custom": True,
        }
        if not active_only or custom_item["active"]:
            items.append(custom_item)

    return {
        "active_provider": active_provider,
        "items": items,
    }
