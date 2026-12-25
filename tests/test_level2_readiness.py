"""Unit tests for Level 2 readiness modules: HMAC audit signing & Vault KV v2 adapter."""
from __future__ import annotations

import io
import json
from unittest.mock import patch

import pytest

from backend_api.shared.audit_signing import (
    get_audit_hmac_status,
    sign_audit_payload,
    verify_audit_payload,
)
from backend_api.shared.vault_secret_provider import VaultKvV2SecretProvider


def test_audit_hmac_sign_verify_and_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PHANTOMNET_AUDIT_HMAC_KEY", raising=False)
    st = get_audit_hmac_status()
    assert st["status"] == "degraded"
    assert st["configured"] is False

    monkeypatch.setenv("PHANTOMNET_AUDIT_HMAC_KEY", "short")
    assert get_audit_hmac_status()["reason"] == "hmac_key_too_short_min_32_chars"

    strong = "a" * 40
    monkeypatch.setenv("PHANTOMNET_AUDIT_HMAC_KEY", strong)
    st_ready = get_audit_hmac_status()
    assert st_ready["status"] == "ready"
    assert st_ready["configured"] is True
    assert strong not in str(st_ready)

    payload = {"action": "decision.approved", "decision_id": "dec-1", "is_simulated": True}
    sig = sign_audit_payload(payload)
    assert verify_audit_payload(payload, sig) is True
    assert verify_audit_payload({**payload, "decision_id": "dec-2"}, sig) is False
    assert verify_audit_payload(payload, "deadbeef") is False


def test_vault_kv_v2_secret_provider_mocked() -> None:
    unconfigured = VaultKvV2SecretProvider(addr="", token="")
    assert unconfigured.configured is False
    assert unconfigured.get("JWT_SECRET_KEY") is None

    provider = VaultKvV2SecretProvider(
        addr="https://vault.internal:8200",
        token="s.fake-test-token",
        mount="secret",
        secret_path="phantomnet/prod",
    )
    assert provider.configured is True

    fake_resp = io.BytesIO(
        json.dumps({"data": {"data": {"JWT_SECRET_KEY": "from-vault-value"}}}).encode("utf-8")
    )
    with patch("urllib.request.urlopen") as mock_open:
        mock_open.return_value.__enter__.return_value = fake_resp
        assert provider.get("JWT_SECRET_KEY") == "from-vault-value"
        req = mock_open.call_args[0][0]
        assert req.full_url == "https://vault.internal:8200/v1/secret/data/phantomnet/prod"
        assert req.headers["X-vault-token"] == "s.fake-test-token"
