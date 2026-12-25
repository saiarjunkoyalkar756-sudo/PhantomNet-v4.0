"""HMAC-SHA256 audit-record signing and verification helper (Level 2 readiness).

Never prints or returns the signing key. Uses constant-time digest comparison
via `hmac.compare_digest`.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Any


def _active_hmac_key() -> str:
    return (
        os.getenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY", "").strip()
        or os.getenv("PHANTOMNET_AUDIT_HMAC_KEY", "").strip()
    )


def get_audit_hmac_status() -> dict[str, Any]:
    """Return secret-free readiness status for HMAC containment/audit signing."""
    key = _active_hmac_key()
    if not key:
        return {
            "status": "degraded",
            "configured": False,
            "reason": "hmac_execution_audit_not_configured",
            "algorithm": "hmac-sha256",
        }
    if len(key) < 32:
        return {
            "status": "degraded",
            "configured": False,
            "reason": "hmac_key_too_short_min_32_chars",
            "algorithm": "hmac-sha256",
        }
    return {
        "status": "ready",
        "configured": True,
        "reason": "hmac_signing_key_configured",
        "algorithm": "hmac-sha256",
    }


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def sign_audit_payload(payload: dict[str, Any], *, key: str | None = None) -> str:
    """Return hex HMAC-SHA256 signature for a canonical JSON audit payload."""
    secret = (key if key is not None else _active_hmac_key()).strip()
    if len(secret) < 32:
        raise ValueError("PHANTOMNET_AUDIT_HMAC_KEY must be at least 32 characters.")
    return hmac.new(secret.encode("utf-8"), _canonical_bytes(payload), hashlib.sha256).hexdigest()


def verify_audit_payload(payload: dict[str, Any], signature: str, *, key: str | None = None) -> bool:
    """Verify HMAC-SHA256 signature in constant time."""
    if not signature:
        return False
    secret = (key if key is not None else _active_hmac_key()).strip()
    if len(secret) < 32:
        return False
    expected = hmac.new(secret.encode("utf-8"), _canonical_bytes(payload), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())
