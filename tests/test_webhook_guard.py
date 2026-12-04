"""Tests for SSRF-safe webhook URL validation and HMAC-SHA256 signing."""
from __future__ import annotations

from backend_api.security.webhook_guard import (
    sign_webhook_payload,
    validate_outbound_webhook_url,
    verify_webhook_signature,
)


def test_blocks_ssrf_targets_and_allows_public_https():
    assert validate_outbound_webhook_url("http://169.254.169.254/latest/meta-data/")[0] is False
    assert validate_outbound_webhook_url("http://127.0.0.1:8080/hook")[0] is False
    assert validate_outbound_webhook_url("https://10.0.0.5/internal")[0] is False
    assert validate_outbound_webhook_url("https://hooks.slack.com/services/T00/B00/XXX") == (True, "ok")


def test_webhook_hmac_signature_and_replay_window():
    body = b'{"event":"alert.created","severity":"critical"}'
    ts, sig = sign_webhook_payload(secret="super-secret-key", payload_bytes=body, timestamp=1700000000)

    assert verify_webhook_signature(
        secret="super-secret-key",
        payload_bytes=body,
        timestamp=ts,
        signature=sig,
        now=1700000100,
    ) is True
    assert verify_webhook_signature(
        secret="super-secret-key",
        payload_bytes=body,
        timestamp=ts,
        signature=sig,
        now=1700000900,
    ) is False
