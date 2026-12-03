"""Tests for digital forensics chain-of-custody verifier."""
from __future__ import annotations

import hashlib

from backend_api.forensics_engine.custody_verifier import verify_forensic_artifact


def test_verify_forensic_artifact_matches_valid_sha256_and_flags_mismatch():
    payload = "2026-12-03T20:00:00Z sshd[123] Accepted publickey"
    expected = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    valid = verify_forensic_artifact(artifact_name="auth.log", content=payload, expected_sha256=expected)
    assert valid.hash_match is True
    assert valid.chain_valid is True
    assert len(valid.signature_hex) == 64

    tampered = verify_forensic_artifact(artifact_name="auth.log", content=payload + " tampered", expected_sha256=expected)
    assert tampered.hash_match is False
    assert tampered.chain_valid is False
