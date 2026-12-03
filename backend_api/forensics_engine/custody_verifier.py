"""Digital Forensics SHA-256 & Chain-of-Custody Verifier."""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass


@dataclass(frozen=True)
class CustodyVerificationResult:
    """Verification result for a forensic evidence artifact."""

    artifact_name: str
    computed_sha256: str
    expected_sha256: str | None
    hash_match: bool
    chain_valid: bool
    signature_hex: str


def verify_forensic_artifact(
    *,
    artifact_name: str,
    content: str,
    expected_sha256: str | None = None,
    custody_key: str = "phantomnet-forensics-dev-key",
) -> CustodyVerificationResult:
    """Compute SHA-256 and HMAC-SHA256 custody seal for an evidence artifact."""
    computed = hashlib.sha256(content.encode("utf-8")).hexdigest()
    expected_clean = expected_sha256.strip().lower() if expected_sha256 else None
    hash_match = True if expected_clean is None else hmac.compare_digest(computed, expected_clean)
    sig = hmac.new(
        custody_key.encode("utf-8"),
        f"{artifact_name}:{computed}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return CustodyVerificationResult(
        artifact_name=artifact_name,
        computed_sha256=computed,
        expected_sha256=expected_clean,
        hash_match=hash_match,
        chain_valid=hash_match,
        signature_hex=sig,
    )
