"""Per-tenant ingestion API key management (SHA-256 hashed) and usage metering."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock


@dataclass(frozen=True)
class IngestionApiKeyRecord:
    """Metadata stored for an issued tenant ingestion API key (no plaintext secret)."""

    key_id: str
    tenant_id: str
    name: str
    key_prefix: str
    key_digest: str
    created_at: str
    revoked: bool = False


class TenantMeteringStore:
    """Thread-safe per-tenant ingestion key store and usage meter."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._keys: dict[str, dict[str, IngestionApiKeyRecord]] = defaultdict(dict)
        self._usage: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    @staticmethod
    def _hash_key(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    def issue_key(self, *, tenant_id: str, name: str) -> tuple[IngestionApiKeyRecord, str]:
        raw_secret = secrets.token_urlsafe(24)
        key_id = f"ing-{secrets.token_hex(6)}"
        prefix = f"pn_ing_{secrets.token_hex(4)}"
        raw_token = f"{prefix}_{raw_secret}"
        record = IngestionApiKeyRecord(
            key_id=key_id,
            tenant_id=tenant_id,
            name=name.strip(),
            key_prefix=prefix,
            key_digest=self._hash_key(raw_token),
            created_at=datetime.now(timezone.utc).isoformat(),
            revoked=False,
        )
        with self._lock:
            self._keys[tenant_id][key_id] = record
        return record, raw_token

    def verify_key(self, *, tenant_id: str, raw_token: str) -> IngestionApiKeyRecord | None:
        candidate = self._hash_key(raw_token)
        with self._lock:
            for rec in self._keys.get(tenant_id, {}).values():
                if not rec.revoked and hmac.compare_digest(rec.key_digest, candidate):
                    return rec
        return None

    def revoke_key(self, *, tenant_id: str, key_id: str) -> bool:
        with self._lock:
            rec = self._keys.get(tenant_id, {}).get(key_id)
            if not rec:
                return False
            self._keys[tenant_id][key_id] = IngestionApiKeyRecord(
                key_id=rec.key_id,
                tenant_id=rec.tenant_id,
                name=rec.name,
                key_prefix=rec.key_prefix,
                key_digest=rec.key_digest,
                created_at=rec.created_at,
                revoked=True,
            )
            return True

    def list_keys(self, *, tenant_id: str) -> list[IngestionApiKeyRecord]:
        with self._lock:
            return list(self._keys.get(tenant_id, {}).values())

    def record_usage(self, *, tenant_id: str, metric: str, amount: int = 1) -> None:
        if amount <= 0:
            return
        with self._lock:
            self._usage[tenant_id][metric] += amount

    def get_usage(self, *, tenant_id: str) -> dict[str, int]:
        with self._lock:
            return dict(self._usage.get(tenant_id, {}))
