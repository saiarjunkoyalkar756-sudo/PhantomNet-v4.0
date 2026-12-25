"""Environment-backed secret retrieval and startup validation."""

from __future__ import annotations

import os
import secrets

from pathlib import Path
from typing import Any, Protocol

from loguru import logger


CRITICAL_SECRET_KEYS = ("JWT_SECRET_KEY", "DB_PASSWORD", "NEO4J_PASSWORD")
BASE_REQUIRED_SECRET_KEYS = ("JWT_SECRET_KEY", "DB_PASSWORD")


class SecretProvider(Protocol):
    """Provider-neutral contract for secret retrieval (names/metadata only in logs)."""

    name: str

    def get(self, key: str) -> str | None: ...
    def metadata(self, key: str) -> dict[str, Any]: ...


class EnvSecretProvider:
    """Default environment-variable secret provider."""

    name = "env"

    def get(self, key: str) -> str | None:
        return os.getenv(key) or None

    def metadata(self, key: str) -> dict[str, Any]:
        return {"key": key, "source": self.name, "present": bool(os.getenv(key)), "version": "env"}


class FileSecretProvider:
    """Reads secrets from mounted files under a configured base directory (e.g. /run/secrets)."""

    name = "file"

    def __init__(self, base_dir: str | Path) -> None:
        self._base_dir = Path(base_dir)

    def _path(self, key: str) -> Path:
        return self._base_dir / key

    def get(self, key: str) -> str | None:
        p = self._path(key)
        if not p.is_file():
            return None
        val = p.read_text(encoding="utf-8").strip()
        return val or None

    def metadata(self, key: str) -> dict[str, Any]:
        p = self._path(key)
        present = p.is_file() and bool(p.read_text(encoding="utf-8").strip())
        ver = str(int(p.stat().st_mtime)) if present else "missing"
        return {"key": key, "source": self.name, "present": present, "version": ver}


def get_active_secret_provider() -> SecretProvider:
    """Return configured SecretProvider (`env` default, `file` for mounted secrets)."""
    choice = os.getenv("PHANTOMNET_SECRET_PROVIDER", "env").strip().lower()
    if choice == "file":
        return FileSecretProvider(os.getenv("PHANTOMNET_SECRET_DIR", "/run/secrets"))
    return EnvSecretProvider()


def get_required_secret_keys() -> tuple[str, ...]:
    """Return required secret keys conditional on enabled graph backend."""
    graph_backend = os.getenv("PHANTOMNET_GRAPH_BACKEND", "postgres").strip().lower()
    if graph_backend == "neo4j":
        return (*BASE_REQUIRED_SECRET_KEYS, "NEO4J_PASSWORD")
    return BASE_REQUIRED_SECRET_KEYS
INSECURE_SECRET_VALUES = {
    "changeme",
    "changeme123",
    "a_very_secret_key_that_should_be_changed",
}
STRICT_ENVIRONMENTS = {"production", "staging"}


def _environment() -> str:
    return os.getenv("ENVIRONMENT", "development").strip().lower()


def _is_strict_environment() -> bool:
    return _environment() in STRICT_ENVIRONMENTS


def get_secret(key: str, generate_if_missing: bool = False) -> str:
    """Retrieve a secret from the environment.

    Development and test environments may receive a process-local random secret when a
    caller explicitly or implicitly allows generation. Production and staging fail closed.
    """
    value = os.getenv(key)
    if value:
        return value

    if _environment() in {"development", "testing"}:
        generate_if_missing = True
    if generate_if_missing and not _is_strict_environment():
        generated_secret = secrets.token_hex(32)
        os.environ[key] = generated_secret
        logger.warning("Generated a temporary development secret; configure it explicitly before deployment", key=key)
        return generated_secret

    logger.critical("Required environment secret is missing", key=key)
    raise ValueError(f"Required secret '{key}' is not set. The application cannot start without it.")


def generate_strong_secret(length_bytes: int = 32) -> str:
    """Generate a cryptographically secure hexadecimal secret for operator provisioning."""
    return secrets.token_hex(length_bytes)


def validate_secrets() -> None:
    """Validate critical secret presence and strength without emitting their values."""
    is_strict = _is_strict_environment()
    provider = get_active_secret_provider()
    for key in get_required_secret_keys():
        value = provider.get(key)
        if not value:
            if is_strict:
                logger.critical("Required environment secret is missing", key=key)
                raise ValueError(f"Required environment secret '{key}' is missing.")
            os.environ[key] = generate_strong_secret()
            logger.warning("Generated a temporary development secret; configure it explicitly before deployment", key=key)
            continue

        if value.lower() in INSECURE_SECRET_VALUES or "changeme" in value.lower():
            message = f"Secret '{key}' uses a known insecure default."
            if is_strict:
                logger.critical("Security audit failed due to insecure configured secret", key=key)
                raise ValueError(message)
            logger.warning("Insecure configured secret detected in non-production environment", key=key)
            continue

        if key in {"DB_PASSWORD", "NEO4J_PASSWORD"} and len(value) < 8:
            message = f"Password '{key}' must be at least 8 characters."
            if is_strict:
                raise ValueError(message)
            logger.warning("Short development password detected", key=key)
        elif key == "JWT_SECRET_KEY" and len(value) < 32:
            message = "JWT_SECRET_KEY must be at least 32 characters."
            if is_strict:
                raise ValueError(message)
            logger.warning("Short development JWT secret detected", key=key)

    logger.info("Startup secret validation completed")
