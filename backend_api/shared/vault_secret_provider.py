"""Opt-in HashiCorp Vault / KV v2 compatible SecretProvider adapter (Level 2 readiness).

Strictly opt-in: never contacts external networks unless explicitly instantiated
and called by an operator with `VAULT_ADDR` and `VAULT_TOKEN` configured.
Never logs or exposes secret values or tokens.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class VaultKvV2SecretProvider:
    """Read-only Vault KV v2 HTTP adapter implementing the SecretProvider contract."""

    def __init__(
        self,
        *,
        addr: str | None = None,
        token: str | None = None,
        mount: str = "secret",
        secret_path: str = "phantomnet",
        timeout: float = 5.0,
    ) -> None:
        self.addr = (addr or os.getenv("VAULT_ADDR", "")).strip().rstrip("/")
        self._token = (token if token is not None else os.getenv("VAULT_TOKEN", "")).strip()
        self.mount = mount.strip("/")
        self.secret_path = secret_path.strip("/")
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.addr and self._token and self.addr.startswith(("https://", "http://")))

    def _fetch_bundle(self) -> dict[str, Any]:
        if not self.configured:
            return {}
        url = f"{self.addr}/v1/{self.mount}/data/{self.secret_path}"
        req = urllib.request.Request(
            url,
            headers={"X-Vault-Token": self._token, "Accept": "application/json"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # nosec B310
                body = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return {}
        data = body.get("data", {})
        inner = data.get("data", {}) if isinstance(data, dict) else {}
        return inner if isinstance(inner, dict) else {}

    def get(self, key: str) -> str | None:
        val = self._fetch_bundle().get(key)
        if val is None:
            return None
        text = str(val).strip()
        return text or None

    def metadata(self, key: str) -> dict[str, Any]:
        return {
            "provider": "vault_kv_v2",
            "configured": self.configured,
            "mount": self.mount,
            "path": self.secret_path,
            "key": key,
            "present": bool(self.get(key)) if self.configured else False,
        }
