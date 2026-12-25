"""Tamper-evident and optionally HMAC-signed audit records.

Hash chaining detects altered exports. HMAC signing authenticates each record when an
operator-provided signing key is available. This does not replace independent archival or
external anchoring for strong immutability guarantees.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import hmac
import json
from typing import Any, Dict, Iterable


GENESIS_HASH = "0" * 64


def _canonical_json(value: Dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _key_bytes(signing_key: str | bytes) -> bytes:
    return signing_key.encode("utf-8") if isinstance(signing_key, str) else signing_key


def _signature(body: Dict[str, Any], record_hash: str, signing_key: str | bytes) -> str:
    message = f"{_canonical_json(body)}:{record_hash}".encode("utf-8")
    return hmac.new(_key_bytes(signing_key), message, sha256).hexdigest()


@dataclass(frozen=True)
class ChainedAuditRecord:
    record_id: str
    timestamp: str
    actor_id: str | None
    action: str
    payload: Dict[str, Any]
    previous_hash: str
    record_hash: str
    signature: str | None = None
    signature_key_id: str | None = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "record_id": self.record_id,
            "timestamp": self.timestamp,
            "actor_id": self.actor_id,
            "action": self.action,
            "payload": self.payload,
            "previous_hash": self.previous_hash,
            "record_hash": self.record_hash,
            "signature": self.signature,
            "signature_key_id": self.signature_key_id,
        }


def append_record(
    record_id: str,
    actor_id: str | None,
    action: str,
    payload: Dict[str, Any],
    previous_hash: str = GENESIS_HASH,
    signing_key: str | bytes | None = None,
    signature_key_id: str | None = None,
) -> ChainedAuditRecord:
    """Append one chained audit record and optionally authenticate it with HMAC-SHA-256."""
    timestamp = datetime.now(timezone.utc).isoformat()
    body = {
        "record_id": record_id,
        "timestamp": timestamp,
        "actor_id": actor_id,
        "action": action,
        "payload": payload,
        "previous_hash": previous_hash,
    }
    record_hash = sha256(_canonical_json(body).encode("utf-8")).hexdigest()
    if signing_key is None:
        return ChainedAuditRecord(record_hash=record_hash, **body)
    if not signature_key_id:
        raise ValueError("signature_key_id is required when a signing_key is supplied")
    return ChainedAuditRecord(
        record_hash=record_hash,
        signature=_signature(body, record_hash, signing_key),
        signature_key_id=signature_key_id,
        **body,
    )


def verify_chain(
    records: Iterable[Dict[str, Any]],
    signing_key: str | bytes | None = None,
    require_signature: bool = False,
    expected_key_id: str | None = None,
    expected_count: int | None = None,
    expected_tail_hash: str | None = None,
) -> bool:
    """Verify record hashes, links, optional HMAC signatures, and optional pinned tail anchor.

    ``require_signature`` rejects unsigned records. Supplying a signing key verifies each
    record signature in constant time and rejects any record with no signature.
    Supplying ``expected_count`` and/or ``expected_tail_hash`` detects tail truncation
    (deletion of trailing audit rows) that a forward hash chain alone cannot catch.
    """
    previous_hash = GENESIS_HASH
    count = 0
    for record in records:
        try:
            body = {
                "record_id": record["record_id"],
                "timestamp": record["timestamp"],
                "actor_id": record.get("actor_id"),
                "action": record["action"],
                "payload": record["payload"],
                "previous_hash": record["previous_hash"],
            }
            record_hash = record["record_hash"]
        except (KeyError, TypeError):
            return False

        expected_hash = sha256(_canonical_json(body).encode("utf-8")).hexdigest()
        if record["previous_hash"] != previous_hash or not hmac.compare_digest(record_hash, expected_hash):
            return False

        signature = record.get("signature")
        key_id = record.get("signature_key_id")
        if require_signature and not signature:
            return False
        if expected_key_id is not None and key_id != expected_key_id:
            return False
        if signing_key is not None:
            if not signature or not key_id:
                return False
            expected_signature = _signature(body, record_hash, signing_key)
            if not hmac.compare_digest(signature, expected_signature):
                return False
        previous_hash = record_hash
        count += 1
    if expected_count is not None and count != expected_count:
        return False
    if expected_tail_hash is not None and not hmac.compare_digest(previous_hash, expected_tail_hash):
        return False
    return True


def create_audit_checkpoint(
    records: Iterable[Dict[str, Any]],
    *,
    signing_key: str | bytes | None = None,
    signature_key_id: str | None = None,
) -> Dict[str, Any]:
    """Create a pin-able tail checkpoint `(record_count, tail_hash)` for tamper/truncation detection."""
    items = list(records)
    count = len(items)
    tail_hash = str(items[-1]["record_hash"]) if items else GENESIS_HASH
    body: Dict[str, Any] = {
        "record_count": count,
        "tail_hash": tail_hash,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if signing_key is not None:
        if not signature_key_id:
            raise ValueError("signature_key_id is required when signing an audit checkpoint")
        body["signature_key_id"] = signature_key_id
        body["signature"] = hmac.new(
            _key_bytes(signing_key), _canonical_json(body).encode("utf-8"), sha256
        ).hexdigest()
    return body


def verify_audit_checkpoint(
    checkpoint: Dict[str, Any],
    *,
    signing_key: str | bytes | None = None,
    expected_key_id: str | None = None,
) -> bool:
    """Verify the structure and optional HMAC signature of a pinned audit checkpoint."""
    try:
        count = int(checkpoint["record_count"])
        tail_hash = str(checkpoint["tail_hash"])
        created_at = str(checkpoint["created_at"])
    except (KeyError, TypeError, ValueError):
        return False
    if count < 0 or len(tail_hash) != 64:
        return False
    if signing_key is None:
        return True
    sig = checkpoint.get("signature")
    key_id = checkpoint.get("signature_key_id")
    if not sig or not key_id:
        return False
    if expected_key_id is not None and key_id != expected_key_id:
        return False
    unsigned_body = {
        "record_count": count,
        "tail_hash": tail_hash,
        "created_at": created_at,
        "signature_key_id": key_id,
    }
    expected_sig = hmac.new(
        _key_bytes(signing_key), _canonical_json(unsigned_body).encode("utf-8"), sha256
    ).hexdigest()
    return hmac.compare_digest(str(sig), expected_sig)
